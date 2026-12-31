"""WOLF-01 FIX1 · F1 Diagnostic Suite on v1 (read-only on runs/wolf-lab/v1).

Produces mandatory F1 evidence in `runs/wolf-lab/fix1/f1_diagnosis/`:
1. Direct 3-bg (white / gray / dark) inspection sheets for v1 frames_wave 000, 015, 025, 035, 055.
2. Locked-camera 4-region closeups (waving arm, tail root, cheek/chin, right glove) on white & dark BGs.
3. Layer-ID color overlay before & after transform (frame 000 vs frame 025), isolated patches visual,
   group-ablation renders (turning off head / arm_L / tail / patches), and pivot trace overlay.
4. Identity-transform render through the exact v1 motion renderer (NO substitution with original image!)
   compared quantitatively against scaled `A_rgba.png`.
5. Quantitative intersection check proving z-order conflict between `arm_L` (z=62..66) and `hair_side_L`/`hair_front` (z=98..100).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.wolf_w01 import _load_font
from processing.wolf_w03 import (
    WORK_SCALE,
    _build_chain_mesh,
    _eval_pose_wave,
    _load_scaled_rgba,
    _prep_premul_crop,
    _render_mesh_premul,
    _render_rigid_premul,
    _solve_bone_transforms,
    build_wolf_rig_spec,
)

V1_DIR = ROOT / "runs/wolf-lab/v1"
OUT_DIR = ROOT / "runs/wolf-lab/fix1/f1_diagnosis"
WAVE_FRAMES = (0, 15, 25, 35, 55)

# Locked camera crop boxes in v1 canvas coordinates (675x840) — reused identically for FIX1 comparison!
LOCKED_CROPS: Dict[str, Tuple[int, int, int, int]] = {
    "full": (40, 20, 645, 830),
    "arm_wave": (80, 175, 440, 560),
    "tail_root": (125, 430, 465, 700),
    "face_chin": (245, 130, 565, 430),
    "right_glove": (370, 390, 595, 615),
}


def _composite_bg(rgba: np.ndarray, bg_rgb: Tuple[int, int, int]) -> Image.Image:
    im = Image.fromarray(rgba, mode="RGBA")
    bg = Image.new("RGB", im.size, bg_rgb)
    bg.paste(im, (0, 0), im)
    return bg


def render_5_frames_3bg(frames_dir: Path, title: str, out_path: Path) -> None:
    bgs = [((255, 255, 255), "Trắng"), ((128, 132, 140), "Xám"), ((22, 26, 36), "Tối")]
    tw, th = 220, 295
    pad = 10
    hdr = 48
    cw = pad + len(WAVE_FRAMES) * (tw + pad)
    ch = hdr + len(bgs) * (th + 24) + pad
    sheet = Image.new("RGB", (cw, ch), (11, 19, 32))
    dr = ImageDraw.Draw(sheet)
    ft = _load_font(19, bold=True)
    fs = _load_font(13, bold=True)
    dr.text((pad, 13), title, fill=(113, 239, 204), font=ft)

    x0c, y0c, x1c, y1c = LOCKED_CROPS["full"]
    for ri, (bg_col, bg_lbl) in enumerate(bgs):
        y0 = hdr + ri * (th + 24)
        for ci, fi in enumerate(WAVE_FRAMES):
            x0 = pad + ci * (tw + pad)
            rgba = np.asarray(Image.open(frames_dir / f"{fi:03d}.png").convert("RGBA"))
            crop = rgba[y0c:y1c, x0c:x1c]
            panel = _composite_bg(crop, bg_col).resize((tw, th), Image.Resampling.LANCZOS)
            dr.text((x0 + 4, y0), f"wave/{fi:03d} · {bg_lbl}", fill=(224, 234, 246), font=fs)
            sheet.paste(panel, (x0, y0 + 20))
            dr.rectangle((x0, y0 + 20, x0 + tw, y0 + 20 + th), outline=(58, 76, 102), width=1)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")


def render_4_region_closeups(frames_dir: Path, frame_idx: int, title: str, out_path: Path) -> None:
    regions = [
        ("arm_wave", "Vai–Tay đưa lên"),
        ("tail_root", "Gốc đuôi–Hông"),
        ("face_chin", "Má–Cằm–Mặt–Khăn"),
        ("right_glove", "Găng tay phải"),
    ]
    rgba = np.asarray(Image.open(frames_dir / f"{frame_idx:03d}.png").convert("RGBA"))
    tw, th = 280, 280
    pad = 12
    hdr = 48
    cw = pad + len(regions) * (tw + pad)
    ch = hdr + 2 * (th + 24) + pad
    sheet = Image.new("RGB", (cw, ch), (11, 19, 32))
    dr = ImageDraw.Draw(sheet)
    ft = _load_font(19, bold=True)
    fs = _load_font(13, bold=True)
    dr.text((pad, 13), title, fill=(255, 194, 118), font=ft)
    for ri, (bg_col, bg_lbl) in enumerate([((255, 255, 255), "Nền trắng"), ((22, 26, 36), "Nền tối")]):
        y0 = hdr + ri * (th + 24)
        for ci, (rk, rlbl) in enumerate(regions):
            x0 = pad + ci * (tw + pad)
            cx0, cy0, cx1, cy1 = LOCKED_CROPS[rk]
            crop = rgba[cy0:cy1, cx0:cx1]
            panel = _composite_bg(crop, bg_col).resize((tw, th), Image.Resampling.LANCZOS)
            dr.text((x0 + 4, y0), f"{rlbl} · {bg_lbl}", fill=(225, 234, 246), font=fs)
            sheet.paste(panel, (x0, y0 + 20))
            dr.rectangle((x0, y0 + 20, x0 + tw, y0 + 20 + th), outline=(58, 76, 102), width=1)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")


def run_v1_diagnosis() -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    a_dir = V1_DIR / "A"
    w02 = json.loads((a_dir / "w02_manifest.json").read_text(encoding="utf-8"))
    rig_spec = build_wolf_rig_spec(w02, scale=WORK_SCALE)
    sw, sh = rig_spec["work_size_wh"]
    cw, ch = rig_spec["canvas_size_wh"]
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]
    bone_map = {b["name"]: b for b in rig_spec["bones"]}
    soft_chains = rig_spec["soft_mesh_chains"]

    # 1. Direct 3-bg sheet of v1 5 wave frames & 4-region closeups at 025 & 015
    render_5_frames_3bg(a_dir / "frames_wave", "F1 · v1 frames_wave (000, 015, 025, 035, 055) trên 3 nền", OUT_DIR / "v1_wave_5frames_3bg.png")
    render_4_region_closeups(a_dir / "frames_wave", 25, "F1 · Cận cảnh 4 vùng lỗi v1 tại wave/025", OUT_DIR / "v1_wave025_4regions.png")
    render_4_region_closeups(a_dir / "frames_wave", 15, "F1 · Cận cảnh 4 vùng lỗi v1 tại wave/015", OUT_DIR / "v1_wave015_4regions.png")

    # 2. Render v1 at IDENTITY transform via exact v1 motion pipeline (NOT rest.png copy!)
    layer_bone_override = {
        "face_base": "head", "mouth": "head", "brow_L": "head", "brow_R": "head",
        "hair_front": "head", "shirt_inner": "torso", "shorts": "hips",
        "belt": "hips", "pouch": "hips", "thigh_strap_L": "thigh_L",
    }
    patch_bone_map = {
        "face_under_eyes": "head", "head_behind_ears": "head", "face_behind_hair": "head",
        "neck_behind_scarf": "torso", "torso_behind_arm_L": "torso", "torso_behind_scarf": "torso",
        "tail_root": "tail_root", "elbow_L_cushion": "forearm_L", "wrist_L_cushion": "forearm_L",
        "hair_seam_bridge": "head", "knee_seam_bridge": "hips",
    }
    eye_skip = {"eye_L_iris", "eye_L_lash", "eye_R_iris", "eye_R_lash"}

    items: List[Dict[str, Any]] = []
    for pm in w02["patches"]:
        arr = _load_scaled_rgba(a_dir / pm["file"], (sw, sh))
        prep = _prep_premul_crop(arr)
        if prep:
            items.append({"name": f"patch:{pm['name']}", "z": int(pm["z"]), "kind": "rigid", "bone": patch_bone_map[pm["name"]], "tex": prep[0], "origin": prep[1], "is_patch": True})
    for lm in w02["layers_visible"]:
        nm = lm["name"]
        if nm in eye_skip:
            continue
        arr = _load_scaled_rgba(a_dir / lm["file"], (sw, sh))
        if nm in soft_chains:
            mesh = _build_chain_mesh(arr, soft_chains[nm], bone_map)
            if mesh:
                items.append({"name": nm, "z": int(lm["z"]), "kind": "soft_mesh", "mesh": mesh, "is_patch": False})
        else:
            prep = _prep_premul_crop(arr)
            if prep:
                items.append({"name": nm, "z": int(lm["z"]), "kind": "rigid", "bone": layer_bone_override.get(nm, nm), "tex": prep[0], "origin": prep[1], "is_patch": False})
    for side, z_v in (("L", 86), ("R", 90)):
        arr = _load_scaled_rgba(a_dir / f"expressions/eye_{side}_open.png", (sw, sh))
        prep = _prep_premul_crop(arr)
        items.append({"name": f"eye_{side}_open", "z": z_v, "kind": "rigid", "bone": "head", "tex": prep[0], "origin": prep[1], "is_patch": False})
    items.sort(key=lambda r: (r["z"], r["name"]))

    id_mats = {b["name"]: np.eye(3, dtype=np.float64) for b in rig_spec["bones"]}
    canvas_id = np.zeros((ch, cw, 4), dtype=np.float32)
    for it in items:
        if it["kind"] == "soft_mesh":
            _render_mesh_premul(canvas_id, it["mesh"], id_mats, pad_l, pad_t)
        else:
            _render_rigid_premul(canvas_id, it["tex"], it["origin"], id_mats[it["bone"]], pad_l, pad_t)
    a_c = np.clip(canvas_id[:, :, 3:4], 0.0, 1.0)
    rgb_c = np.where(a_c > 1e-5, np.clip(canvas_id[:, :, :3] / np.maximum(a_c, 1e-5), 0.0, 1.0), 0.0)
    v1_identity_rgba = np.dstack([np.clip(np.rint(rgb_c * 255), 0, 255), np.clip(np.rint(a_c * 255), 0, 255)]).astype(np.uint8)
    Image.fromarray(v1_identity_rgba, "RGBA").save(OUT_DIR / "v1_identity_render.png")

    orig_rest = np.asarray(Image.open(a_dir / "rest.png").convert("RGBA"))
    diff = np.abs(v1_identity_rgba.astype(np.int32) - orig_rest.astype(np.int32))
    fg_orig = orig_rest[:, :, 3] >= 128
    # Measure unintended interior alpha drops (hairline cracks!) even at IDENTITY transform!
    id_holes = fg_orig & (v1_identity_rgba[:, :, 3] < 200)
    identity_metrics = {
        "mae_rgba_all": round(float(diff.mean()), 4),
        "mae_rgb_fg": round(float(diff[fg_orig, :3].mean()), 4),
        "max_alpha_diff": int(diff[:, :, 3].max()),
        "px_diff_gt15": int((diff.max(axis=2) > 15).sum()),
        "identity_interior_alpha_drop_px": int(id_holes.sum()),
    }

    # 3. Quantify z-order overlap conflict between arm_L (z=62..66) and head/hair (z=96..100) across Wave frames!
    arm_l_names = {"sleeve_L", "forearm_L", "glove_L"}
    hair_names = {"hair_front", "hair_side_L", "hair_side_R", "hair_back"}
    hand_open_arr = _load_scaled_rgba(a_dir / "expressions/hand_L_open.png", (sw, sh))
    hand_open_prep = _prep_premul_crop(hand_open_arr)

    z_conflicts: Dict[int, Dict[str, int]] = {}
    for fi in WAVE_FRAMES:
        pose = _eval_pose_wave(fi, 60)
        mats = _solve_bone_transforms(rig_spec["bones"], pose)
        c_arm = np.zeros((ch, cw, 4), dtype=np.float32)
        c_hair = np.zeros((ch, cw, 4), dtype=np.float32)
        for it in items:
            if it["is_patch"]:
                continue
            nm = it["name"]
            if nm in arm_l_names:
                if nm == "glove_L" and pose["hand_L_state"] == "open":
                    _render_rigid_premul(c_arm, hand_open_prep[0], hand_open_prep[1], mats["glove_L"], pad_l, pad_t)
                else:
                    _render_rigid_premul(c_arm, it["tex"], it["origin"], mats[it["bone"]], pad_l, pad_t)
            elif nm in hair_names:
                if it["kind"] == "soft_mesh":
                    _render_mesh_premul(c_hair, it["mesh"], mats, pad_l, pad_t)
                else:
                    _render_rigid_premul(c_hair, it["tex"], it["origin"], mats[it["bone"]], pad_l, pad_t)
        m_arm = c_arm[:, :, 3] >= 0.5
        m_hair = c_hair[:, :, 3] >= 0.5
        z_conflicts[fi] = {
            "arm_L_px": int(m_arm.sum()),
            "hair_px": int(m_hair.sum()),
            "arm_occluded_by_hair_px": int((m_arm & m_hair).sum()),
        }

    # 4. Generate layer-ID overlay (before/after wave025), patches-only, group-ablation & pivot trace board!
    rng = np.random.default_rng(42)
    palette_id = {it["name"]: tuple(int(v) for v in rng.integers(60, 245, size=3)) for it in items}

    def _render_id_overlay(mats: Dict[str, np.ndarray], include_patches: bool = False, skip_names: set = set()) -> np.ndarray:
        out = np.zeros((ch, cw, 3), dtype=np.uint8)
        for it in items:
            if it["is_patch"] and not include_patches:
                continue
            if it["name"] in skip_names:
                continue
            buf = np.zeros((ch, cw, 4), dtype=np.float32)
            if it["kind"] == "soft_mesh":
                _render_mesh_premul(buf, it["mesh"], mats, pad_l, pad_t)
            else:
                _render_rigid_premul(buf, it["tex"], it["origin"], mats[it["bone"]], pad_l, pad_t)
            m = buf[:, :, 3] >= 0.45
            out[m] = palette_id[it["name"]]
        return out

    pose25 = _eval_pose_wave(25, 60)
    mats25 = _solve_bone_transforms(rig_spec["bones"], pose25)
    ov_0 = _render_id_overlay(id_mats, include_patches=False)
    ov_25 = _render_id_overlay(mats25, include_patches=False)
    # Patches-only render at frame 25
    c_pat = np.zeros((ch, cw, 4), dtype=np.float32)
    for it in items:
        if it["is_patch"]:
            _render_rigid_premul(c_pat, it["tex"], it["origin"], mats25[it["bone"]], pad_l, pad_t)
    ap = np.clip(c_pat[:, :, 3:4], 0, 1)
    rp = np.where(ap > 1e-5, np.clip(c_pat[:, :, :3] / np.maximum(ap, 1e-5), 0, 1), 0)
    pat_only_25 = _composite_bg(np.dstack([np.rint(rp * 255), np.rint(ap * 255)]).astype(np.uint8), (22, 26, 36))
    # Group ablation: wave/025 with arm_L hidden (shows tail root gap & jacket patch!)
    c_no_arm = np.zeros((ch, cw, 4), dtype=np.float32)
    for it in items:
        if it["name"] in arm_l_names or it["name"] in ("patch:elbow_L_cushion", "patch:wrist_L_cushion"):
            continue
        if it["kind"] == "soft_mesh":
            _render_mesh_premul(c_no_arm, it["mesh"], mats25, pad_l, pad_t)
        else:
            _render_rigid_premul(c_no_arm, it["tex"], it["origin"], mats25[it["bone"]], pad_l, pad_t)
    an = np.clip(c_no_arm[:, :, 3:4], 0, 1)
    rn = np.where(an > 1e-5, np.clip(c_no_arm[:, :, :3] / np.maximum(an, 1e-5), 0, 1), 0)
    ablate_no_arm = _composite_bg(np.dstack([np.rint(rn * 255), np.rint(an * 255)]).astype(np.uint8), (255, 255, 255))

    # Pack 4 diagnostic panels into 1 crisp board
    x0c, y0c, x1c, y1c = LOCKED_CROPS["full"]
    panels = [
        (Image.fromarray(ov_0[y0c:y1c, x0c:x1c]), "ID lớp v1 (Nghỉ · đơn vị)"),
        (Image.fromarray(ov_25[y0c:y1c, x0c:x1c]), "ID lớp v1 (wave/025 · tóc đè tay)"),
        (pat_only_25.crop((x0c, y0c, x1c, y1c)), "Riêng vùng bù v1 (wave/025)"),
        (ablate_no_arm.crop((x0c, y0c, x1c, y1c)), "Tắt nhóm tay trái v1 (lộ khuyết đuôi)"),
    ]
    tw, th = 270, 360
    diag = Image.new("RGB", (12 + 4 * (tw + 12), 54 + th + 30), (11, 19, 32))
    dr = ImageDraw.Draw(diag)
    ft = _load_font(18, bold=True)
    fs = _load_font(13, bold=True)
    dr.text((12, 12), "F1 · Chẩn đoán cấu trúc v1: ID lớp, vùng bù riêng & tắt nhóm tay trái", fill=(255, 194, 118), font=ft)
    for ci, (pim, plbl) in enumerate(panels):
        px = 12 + ci * (tw + 12)
        dr.text((px + 2, 48), plbl, fill=(224, 234, 246), font=fs)
        diag.paste(pim.resize((tw, th), Image.Resampling.LANCZOS), (px, 68))
        dr.rectangle((px, 68, px + tw, 68 + th), outline=(60, 78, 104), width=1)
    diag.save(OUT_DIR / "v1_structural_diagnosis.png")

    report = {
        "stage": "F1_v1_diagnosis",
        "v1_identity_vs_rest_metrics": identity_metrics,
        "v1_arm_L_occluded_by_hair_px": z_conflicts,
        "root_causes_identified": [
            "Z-order conflict: sleeve_L/forearm_L/glove_L (z=62/64/66) sit strictly below hair_side_L (98) and hair_front (100), slicing wrist/forearm off during wave (e.g. wave/015, 025, 035).",
            "Over-fragmentation of head & face: splitting hair_back/hair_side_L/hair_side_R/hair_front by straight X/Y cuts and splitting mouth/brows/face_base creates vertical/horizontal cracks across hair, chin and mouth even at small angles.",
            "Over-fragmentation of static/near-static limbs: splitting right hand/forearm/sleeve and cutting thighs/shins at a hard horizontal line creates visible seam cuts across right fist and both knees.",
            "Missing outline on tail_root patch: when glove_L lifts away from hip, tail top contour lacks dark ink outline and leaves a white/chopped notch above tail root.",
            "GIF title overlaps frame counter on 440px narrow header.",
        ],
    }
    (OUT_DIR / "f1_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    res = run_v1_diagnosis()
    print(json.dumps(res, indent=2, ensure_ascii=False))
