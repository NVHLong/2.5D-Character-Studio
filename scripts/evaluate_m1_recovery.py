"""M1-01 recovery quality evaluation: Godot gap verification and 3-way synthetic occlusion benchmark.

Compares:
  1. Current interior reflection (experimental adapter mirroring scripts/m1.py without modifying it)
  2. OpenCV Telea inpainting (cv2.INPAINT_TELEA)
  3. LaMa (advimman/lama + big-lama) via isolated subprocess in runs/m1-tools/lama/.venv

Strictly read-only on runs/m1/20261229-175700-78967 and production files.
Runs offline on CPU only.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_M1_RUN = ROOT / "runs" / "m1" / "20261229-175700-78967"
LAMA_PYTHON = ROOT / "runs" / "m1-tools" / "lama" / ".venv" / "Scripts" / "python.exe"
LAMA_REPO = ROOT / "runs" / "m1-tools" / "lama" / "repo"
LAMA_WEIGHTS_DIR = ROOT / "runs" / "m1-tools" / "lama" / "weights" / "big-lama"
LAMA_CKPT_PATH = (LAMA_WEIGHTS_DIR / "models" / "best.ckpt").resolve()
EXPECTED_LAMA_CKPT_SHA256 = "fccb7adffd53ec0974ee5503c3731c2c2f1e7e07856fd9228cdcc0b46fd5d423"
DEFAULT_SEED = 20261229

POSES = [(-9, 0), (9, 0), (0, -6), (0, 6)]

# Deterministic synthetic occlusion strip definitions on visible parts of front (torso, belt, thighs)
# and crossed (rear_hem). Reflection limits mirror scripts/m1.py where defined; belt has no donor
# entry in scripts/m1.py and uses limit = strip_width (8 px) for apples-to-apples testing.
OCCLUSION_SPECS = [
    {
        "region_id": "front_torso_belt",
        "character": "front",
        "part": "torso",
        "neighbor": "belt",
        "strip_width_px": 10,
        "reflection_limit_px": 12,
        "texture_class": "textured",
        "note": "Dải biên dưới thân áo sát thắt lưng (có họa tiết/nếp giáp)",
    },
    {
        "region_id": "front_torso_right_arm",
        "character": "front",
        "part": "torso",
        "neighbor": "right_upper_arm",
        "strip_width_px": 10,
        "reflection_limit_px": 10,
        "texture_class": "textured",
        "note": "Dải biên vai thân áo sát bắp tay phải (có họa tiết/viền áo)",
    },
    {
        "region_id": "front_belt_torso",
        "character": "front",
        "part": "belt",
        "neighbor": "torso",
        "strip_width_px": 8,
        "reflection_limit_px": 8,
        "texture_class": "textured",
        "note": "Dải biên trên thắt lưng sát thân áo (dải hẹp, họa tiết mạnh; belt chưa có quy tắc donor trong m1.py)",
    },
    {
        "region_id": "front_belt_hem",
        "character": "front",
        "part": "belt",
        "neighbor": "hem",
        "strip_width_px": 8,
        "reflection_limit_px": 8,
        "texture_class": "textured",
        "note": "Dải biên dưới thắt lưng sát tà trước (dải hẹp, họa tiết mạnh; belt chưa có quy tắc donor trong m1.py)",
    },
    {
        "region_id": "front_left_thigh_hem",
        "character": "front",
        "part": "left_thigh",
        "neighbor": "hem",
        "strip_width_px": 12,
        "reflection_limit_px": 14,
        "texture_class": "flat",
        "note": "Dải biên trên đùi trái sát tà trước (mảng màu phẳng)",
    },
    {
        "region_id": "front_right_thigh_shin",
        "character": "front",
        "part": "right_thigh",
        "neighbor": "right_shin",
        "strip_width_px": 10,
        "reflection_limit_px": 10,
        "texture_class": "flat",
        "note": "Dải biên dưới đùi phải sát cẳng chân (mảng màu rất phẳng)",
    },
    {
        "region_id": "crossed_rear_hem_bag",
        "character": "crossed",
        "part": "rear_hem",
        "neighbor": "bag",
        "strip_width_px": 10,
        "reflection_limit_px": 12,
        "texture_class": "flat",
        "note": "Dải biên tà sau crossed sát túi (mảng vải màu phẳng)",
    },
    {
        "region_id": "crossed_rear_hem_hem",
        "character": "crossed",
        "part": "rear_hem",
        "neighbor": "hem",
        "strip_width_px": 10,
        "reflection_limit_px": 12,
        "texture_class": "textured",
        "note": "Dải biên tà sau crossed sát tà trước (có nếp/họa tiết tương phản cao)",
    },
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_rgba(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.array(im.convert("RGBA"))


def save_png(path: Path, arr: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(path)


def get_peak_working_set_mib() -> float:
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

    pmc = PROCESS_MEMORY_COUNTERS()
    pmc.cb = ctypes.sizeof(pmc)
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi = ctypes.windll.psapi
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    psapi.GetProcessMemoryInfo.restype = ctypes.c_int
    psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    return round(pmc.PeakWorkingSetSize / (1024**2), 3)


def get_current_rss_mib() -> float:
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

    pmc = PROCESS_MEMORY_COUNTERS()
    pmc.cb = ctypes.sizeof(pmc)
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi = ctypes.windll.psapi
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    psapi.GetProcessMemoryInfo.restype = ctypes.c_int
    psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    return round(pmc.WorkingSetSize / (1024**2), 3)


# ---------------------------------------------------------------------------
# Work Item 1: Independently recalculate Godot gap counts vs summary.json
# ---------------------------------------------------------------------------


def verify_godot_gaps(m1_run_dir: Path = DEFAULT_M1_RUN) -> dict[str, Any]:
    cases = json.loads((m1_run_dir / "cases.json").read_text(encoding="utf8"))
    expected_summary = json.loads((m1_run_dir / "summary.json").read_text(encoding="utf8"))

    recomputed: dict[str, Any] = {}
    discrepancies: list[dict[str, Any]] = []

    for character, parts in cases.items():
        char_dir = m1_run_dir / character
        reassembled = load_rgba(char_dir / "reassembled.png")
        qreport = json.loads((char_dir / "quality_report.json").read_text(encoding="utf8"))

        per_layer: dict[str, Any] = {}
        per_pose_totals: dict[str, dict[str, int]] = {}
        pose_keys = [f"{dx}_{angle}" for dx, angle in POSES]
        metric_keys = ("before", "after", "near_before", "near_after", "exposed_recovery")
        for pk in pose_keys:
            per_pose_totals[pk] = {mk: 0 for mk in metric_keys}

        for part in parts:
            moving = load_rgba(char_dir / "layers" / f"{part}.png")[:, :, 3] >= 128
            static = (reassembled[:, :, 3] >= 128) & (~moving)
            near = moving & (cv2.distanceTransform((~static).astype(np.uint8), cv2.DIST_L2, 5) <= 10.0)
            per_layer[part] = {}
            for dx, angle in POSES:
                pk = f"{dx}_{angle}"
                f0 = load_rgba(char_dir / "checks" / f"{part}_{dx}_{angle}_0.png")
                f1 = load_rgba(char_dir / "checks" / f"{part}_{dx}_{angle}_1.png")
                if f0.shape != reassembled.shape or f1.shape != reassembled.shape:
                    discrepancies.append(
                        {"scope": "canvas", "character": character, "part": part, "pose": pk}
                    )
                h0 = moving & (f0[:, :, 3] < 128)
                h1 = moving & (f1[:, :, 3] < 128)
                introduced = int((h1 & (~h0)).sum())
                if introduced > 0:
                    discrepancies.append(
                        {
                            "scope": "introduced_holes",
                            "character": character,
                            "part": part,
                            "pose": pk,
                            "count": introduced,
                        }
                    )
                row = {
                    "before": int(h0.sum()),
                    "after": int(h1.sum()),
                    "near_before": int((near & h0).sum()),
                    "near_after": int((near & h1).sum()),
                    "exposed_recovery": int(np.any(f0 != f1, axis=2).sum()),
                }
                per_layer[part][pk] = row
                for mk in metric_keys:
                    per_pose_totals[pk][mk] += row[mk]

                # Compare against quality_report.json motion entry
                q_row = qreport.get("motion", {}).get(part, {}).get(pk)
                if q_row != row:
                    discrepancies.append(
                        {
                            "scope": "quality_report_motion",
                            "character": character,
                            "part": part,
                            "pose": pk,
                            "recomputed": row,
                            "recorded": q_row,
                        }
                    )

        # Compare per-pose totals against summary.json
        for pk in pose_keys:
            exp_row = expected_summary[character]["summary"][pk]
            if per_pose_totals[pk] != exp_row:
                discrepancies.append(
                    {
                        "scope": "summary_pose",
                        "character": character,
                        "pose": pk,
                        "recomputed": per_pose_totals[pk],
                        "recorded": exp_row,
                    }
                )

        grand_totals = {
            mk: sum(per_pose_totals[pk][mk] for pk in pose_keys) for mk in metric_keys
        }
        expected_grand = {
            mk: sum(expected_summary[character]["summary"][pk][mk] for pk in pose_keys)
            for mk in metric_keys
        }
        recomputed[character] = {
            "layer_count": len(parts),
            "per_pose": per_pose_totals,
            "grand_totals": grand_totals,
            "expected_grand_totals": expected_grand,
            "near_before_delta": grand_totals["near_before"] - expected_grand["near_before"],
            "near_after_delta": grand_totals["near_after"] - expected_grand["near_after"],
            "per_layer": per_layer,
        }

    return {
        "source_run": m1_run_dir.relative_to(ROOT).as_posix()
        if m1_run_dir.is_relative_to(ROOT)
        else str(m1_run_dir),
        "alpha_threshold": 128,
        "near_distance_px": 10,
        "poses": [f"{dx}_{angle}" for dx, angle in POSES],
        "characters": recomputed,
        "discrepancies": discrepancies,
        "exact_match": len(discrepancies) == 0,
    }


# ---------------------------------------------------------------------------
# Work Item 2: Synthetic occlusion test cases (strict input / answer split)
# ---------------------------------------------------------------------------


def prepare_masked_input(layer_rgba: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Return a copy of layer_rgba with all pixels inside mask strictly zeroed (RGBA=0)."""
    if layer_rgba.ndim != 3 or layer_rgba.shape[2] != 4:
        raise ValueError(f"Expected HxWx4 RGBA array, got {layer_rgba.shape}")
    if mask.shape != layer_rgba.shape[:2]:
        raise ValueError(f"Mask shape {mask.shape} does not match canvas {layer_rgba.shape[:2]}")
    masked = layer_rgba.copy()
    masked[mask.astype(bool)] = 0
    return masked


@dataclass
class OcclusionCase:
    region_id: str
    character: str
    part: str
    neighbor: str
    strip_width_px: int
    reflection_limit_px: int
    texture_class: str
    note: str
    seed: int
    canvas_hw: tuple[int, int]
    mask: np.ndarray  # HxW bool
    masked_input_rgba: np.ndarray  # HxWx4 uint8, strictly zeroed inside mask
    orig_alpha: np.ndarray  # HxW uint8 (255 inside mask, original alpha outside)
    gt_rgb_only: np.ndarray  # HxWx3 uint8, strictly kept separate for scoring ONLY
    orig_rgba_for_scoring: np.ndarray  # HxWx4 uint8, strictly for scoring/outside-mask checks
    metadata: dict[str, Any]


def build_occlusion_cases(
    m1_run_dir: Path = DEFAULT_M1_RUN, seed: int = DEFAULT_SEED
) -> list[OcclusionCase]:
    # Seed RNGs deterministically (mask geometry is deterministic from Euclidean distance transform)
    _ = np.random.default_rng(seed)
    cases: list[OcclusionCase] = []

    for spec in OCCLUSION_SPECS:
        char_dir = m1_run_dir / spec["character"]
        layer_rgba = load_rgba(char_dir / "layers" / f"{spec['part']}.png")
        nbr_rgba = load_rgba(char_dir / "layers" / f"{spec['neighbor']}.png")

        part_opaque = layer_rgba[:, :, 3] == 255
        nbr_opaque = nbr_rgba[:, :, 3] == 255
        dist_from_nbr = cv2.distanceTransform((~nbr_opaque).astype(np.uint8), cv2.DIST_L2, 5)
        mask = part_opaque & (dist_from_nbr > 0.0) & (dist_from_nbr <= float(spec["strip_width_px"]))
        if not mask.any():
            raise RuntimeError(f"Empty synthetic occlusion mask for {spec['region_id']}")

        # Compute objective local texture statistics on the masked strip
        gray = cv2.cvtColor(layer_rgba[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        grad = np.hypot(gx, gy)

        ys, xs = np.where(mask)
        bbox_xyxy = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
        centroid_xy = [round(float(xs.mean()), 2), round(float(ys.mean()), 2)]

        # Strict separation: masked_input_rgba has zeroed RGBA inside mask
        masked_input = prepare_masked_input(layer_rgba, mask)
        gt_rgb_only = np.zeros_like(layer_rgba[:, :, :3])
        gt_rgb_only[mask] = layer_rgba[mask, :3]

        meta = {
            "region_id": spec["region_id"],
            "character": spec["character"],
            "part": spec["part"],
            "neighbor": spec["neighbor"],
            "strip_width_px": spec["strip_width_px"],
            "reflection_limit_px": spec["reflection_limit_px"],
            "texture_class": spec["texture_class"],
            "note": spec["note"],
            "seed": seed,
            "canvas_hw": [int(layer_rgba.shape[0]), int(layer_rgba.shape[1])],
            "mask_pixels": int(mask.sum()),
            "visible_donor_pixels": int((part_opaque & (~mask)).sum()),
            "bbox_xyxy": bbox_xyxy,
            "centroid_xy": centroid_xy,
            "grad_median": round(float(np.median(grad[mask])), 2),
            "grad_mean": round(float(grad[mask].mean()), 2),
            "rgb_std": round(float(layer_rgba[mask, :3].std()), 2),
        }

        cases.append(
            OcclusionCase(
                region_id=spec["region_id"],
                character=spec["character"],
                part=spec["part"],
                neighbor=spec["neighbor"],
                strip_width_px=spec["strip_width_px"],
                reflection_limit_px=spec["reflection_limit_px"],
                texture_class=spec["texture_class"],
                note=spec["note"],
                seed=seed,
                canvas_hw=(int(layer_rgba.shape[0]), int(layer_rgba.shape[1])),
                mask=mask,
                masked_input_rgba=masked_input,
                orig_alpha=layer_rgba[:, :, 3].copy(),
                gt_rgb_only=gt_rgb_only,
                orig_rgba_for_scoring=layer_rgba,
                metadata=meta,
            )
        )
    return cases


# ---------------------------------------------------------------------------
# Work Item 3: Solvers (Reflection adapter, OpenCV Telea adapter, LaMa adapter)
# ---------------------------------------------------------------------------


def _ensure_scipy_path() -> None:
    deps = (ROOT / "models" / "vitpose-deps").resolve()
    if deps.is_dir() and str(deps) not in sys.path:
        sys.path.insert(0, str(deps))


def run_reflection_adapter(
    masked_rgba: np.ndarray,
    eval_mask: np.ndarray,
    limit_px: int,
    target_alpha: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Experimental adapter mirroring scripts/m1.py reconstruct() without editing production code.

    Receives ONLY masked_rgba (already zeroed inside eval_mask) and eval_mask.
    Returns (output_rgba, filled_mask, inference_seconds).
    """
    _ensure_scipy_path()
    from scipy.ndimage import distance_transform_edt

    t0 = time.perf_counter()
    # Defensive clear inside eval_mask so ground truth can never be read even if caller forgot
    clean = prepare_masked_input(masked_rgba, eval_mask)
    h, w = clean.shape[:2]

    support = (clean[:, :, 3] == 255).astype(np.uint8)
    core = cv2.erode(support, np.ones((5, 5), np.uint8)) > 0

    out_rgba = clean.copy()
    filled = np.zeros((h, w), dtype=bool)

    if core.any():
        distance, nearest = distance_transform_edt(~core, return_indices=True)
        target = eval_mask & (distance <= float(limit_px + 2))
        y, x = np.where(target)
        if len(y) > 0:
            sy, sx = nearest[:, y, x]
            ry = np.clip(2 * sy - y, 0, h - 1)
            rx = np.clip(2 * sx - x, 0, w - 1)
            ok = core[ry, rx]
            out_rgba[y, x, :3] = clean[np.where(ok, ry, sy), np.where(ok, rx, sx), :3]
            out_rgba[y, x, 3] = target_alpha[y, x]
            filled[y, x] = True

    elapsed = time.perf_counter() - t0
    return out_rgba, filled, elapsed


def run_telea_adapter(
    masked_rgba: np.ndarray,
    eval_mask: np.ndarray,
    target_alpha: np.ndarray,
    radius: int = 3,
) -> tuple[np.ndarray, np.ndarray, float]:
    """OpenCV Telea inpainting adapter operating strictly on visible donor pixels (alpha==255).

    Transparent exterior pixels (alpha < 255) are marked unknown alongside eval_mask so Telea
    does not bleed black (0,0,0) exterior into boundary strips; output RGB is composited
    strictly inside eval_mask and RGBA outside eval_mask is preserved bit-for-bit.
    """
    t0 = time.perf_counter()
    clean = prepare_masked_input(masked_rgba, eval_mask)
    visible_donor = clean[:, :, 3] == 255
    inpaint_mask = (~visible_donor).astype(np.uint8) * 255

    # Zero all unknown pixels before passing to cv2.inpaint
    clean_rgb = clean[:, :, :3].copy()
    clean_rgb[~visible_donor] = 0
    bgr = cv2.cvtColor(clean_rgb, cv2.COLOR_RGB2BGR)
    inpainted_bgr = cv2.inpaint(bgr, inpaint_mask, float(radius), cv2.INPAINT_TELEA)
    inpainted_rgb = cv2.cvtColor(inpainted_bgr, cv2.COLOR_BGR2RGB)

    out_rgba = clean.copy()
    m_bool = eval_mask.astype(bool)
    out_rgba[m_bool, :3] = inpainted_rgb[m_bool]
    out_rgba[m_bool, 3] = target_alpha[m_bool]
    filled = m_bool.copy()

    elapsed = time.perf_counter() - t0
    return out_rgba, filled, elapsed


# ---------------------------------------------------------------------------
# LaMa preprocessing, checkpoint verification, compositing & isolated worker
# ---------------------------------------------------------------------------


def verify_lama_checkpoint(ckpt_path: Path = LAMA_CKPT_PATH) -> str:
    """Strictly verify checkpoint path and SHA-256 before loading; reject arbitrary paths."""
    resolved = ckpt_path.resolve()
    if resolved != LAMA_CKPT_PATH:
        raise ValueError(
            f"Refusing arbitrary checkpoint path: {resolved} (expected {LAMA_CKPT_PATH})"
        )
    if not resolved.is_file():
        raise FileNotFoundError(f"LaMa checkpoint missing: {resolved}")
    digest = sha256_file(resolved)
    if digest != EXPECTED_LAMA_CKPT_SHA256:
        raise ValueError(
            f"LaMa checkpoint SHA-256 mismatch: got {digest}, expected {EXPECTED_LAMA_CKPT_SHA256}"
        )
    return digest


def prepare_lama_tensors(
    masked_rgba: np.ndarray, eval_mask: np.ndarray, pad_modulo: int = 8
) -> tuple[np.ndarray, np.ndarray, tuple[int, int]]:
    """Zero all unknown pixels BEFORE padding to modulo 8 (prevents border reflection leakage).

    Returns:
      - img_padded: H_pad x W_pad x 3 uint8 (strictly 0 inside unknown region before padding)
      - mask_padded: H_pad x W_pad uint8 in {0, 1} (1 = unknown / to inpaint)
      - orig_hw: (H, W)
    """
    clean = prepare_masked_input(masked_rgba, eval_mask)
    h, w = clean.shape[:2]

    # Visible donor pixels are opaque pixels outside eval_mask
    visible_donor = (clean[:, :, 3] == 255) & (~eval_mask.astype(bool))
    unknown = ~visible_donor

    # CRITICAL: clear unknown RGB BEFORE any padding/reflection/resizing
    clean_rgb = clean[:, :, :3].copy()
    clean_rgb[unknown] = 0

    pad_h = (pad_modulo - (h % pad_modulo)) % pad_modulo
    pad_w = (pad_modulo - (w % pad_modulo)) % pad_modulo
    if pad_h > 0 or pad_w > 0:
        img_padded = np.pad(clean_rgb, ((0, pad_h), (0, pad_w), (0, 0)), mode="reflect")
        mask_padded = np.pad(
            unknown.astype(np.uint8), ((0, pad_h), (0, pad_w)), mode="constant", constant_values=1
        )
        # Re-enforce zero inside any padded unknown pixels
        img_padded[mask_padded > 0] = 0
    else:
        img_padded = clean_rgb
        mask_padded = unknown.astype(np.uint8)

    return img_padded, mask_padded, (h, w)


def composite_lama_output(
    masked_rgba: np.ndarray,
    eval_mask: np.ndarray,
    raw_pred_rgb: np.ndarray,
    target_alpha: np.ndarray,
) -> np.ndarray:
    """Crop raw LaMa RGB to canvas, composite RGB strictly inside eval_mask, preserve alpha."""
    h, w = masked_rgba.shape[:2]
    pred_cropped = raw_pred_rgb[:h, :w, :3]
    if pred_cropped.shape != (h, w, 3):
        raise ValueError(f"Cropped LaMa prediction shape {pred_cropped.shape} != {(h, w, 3)}")
    out_rgba = masked_rgba.copy()
    m_bool = eval_mask.astype(bool)
    out_rgba[m_bool, :3] = pred_cropped[m_bool]
    out_rgba[m_bool, 3] = target_alpha[m_bool]
    return out_rgba


def _run_lama_worker(job_json: Path, result_json: Path) -> int:
    """Executed inside runs/m1-tools/lama/.venv/Scripts/python.exe only."""
    import psutil
    import torch
    import yaml
    from omegaconf import OmegaConf

    job = json.loads(job_json.read_text(encoding="utf8"))
    seed = int(job.get("seed", DEFAULT_SEED))
    torch.manual_seed(seed)
    np.random.seed(seed)

    proc = psutil.Process(os.getpid())
    rss_before_load_mib = round(proc.memory_info().rss / (1024**2), 3)

    # 1. Verify official checkpoint path & SHA-256 before loading
    ckpt_path = Path(job["ckpt_path"])
    verified_sha = verify_lama_checkpoint(ckpt_path)

    # 2. Load advimman/lama FFCResNetGenerator once (model_load_s separated from inference_s)
    if str(LAMA_REPO) not in sys.path:
        sys.path.insert(0, str(LAMA_REPO))
    from saicinpainting.training.modules.ffc import FFCResNetGenerator

    cfg_path = LAMA_WEIGHTS_DIR / "config.yaml"
    cfg = OmegaConf.create(yaml.safe_load(cfg_path.read_text(encoding="utf8")))
    gen_cfg = OmegaConf.to_container(cfg.generator, resolve=True)
    gen_kind = gen_cfg.pop("kind")
    if gen_kind != "ffc_resnet":
        raise ValueError(f"Unexpected generator kind: {gen_kind}")

    t_load = time.perf_counter()
    model = FFCResNetGenerator(**gen_cfg)
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    gen_sd = {
        k[len("generator.") :]: v
        for k, v in ckpt["state_dict"].items()
        if k.startswith("generator.")
    }
    model.load_state_dict(gen_sd, strict=True)
    model.eval()
    model_load_s = round(time.perf_counter() - t_load, 4)
    rss_after_load_mib = round(proc.memory_info().rss / (1024**2), 3)

    region_results: dict[str, Any] = {}
    for item in job["items"]:
        rid = item["region_id"]
        masked_rgba = load_rgba(Path(item["masked_input_path"]))
        mask_u8 = np.array(Image.open(item["mask_path"]).convert("L"))
        eval_mask = mask_u8 > 0
        alpha_u8 = np.array(Image.open(item["target_alpha_path"]).convert("L"))

        t_inf = time.perf_counter()
        img_pad, mask_pad, (orig_h, orig_w) = prepare_lama_tensors(masked_rgba, eval_mask, 8)
        img_t = torch.from_numpy(img_pad.astype(np.float32) / 255.0).permute(2, 0, 1).unsqueeze(0)
        mask_t = torch.from_numpy(mask_pad.astype(np.float32)).unsqueeze(0).unsqueeze(0)
        inp_t = torch.cat([img_t * (1.0 - mask_t), mask_t], dim=1)
        with torch.no_grad():
            pred_t = model(inp_t)
        pred_np = pred_t[0].permute(1, 2, 0).detach().cpu().numpy()[:orig_h, :orig_w]
        raw_pred_u8 = np.clip(np.round(pred_np * 255.0), 0, 255).astype(np.uint8)
        out_rgba = composite_lama_output(masked_rgba, eval_mask, raw_pred_u8, alpha_u8)
        infer_s = round(time.perf_counter() - t_inf, 4)

        out_path = Path(item["output_rgba_path"])
        save_png(out_path, out_rgba)
        mi = proc.memory_info()
        region_results[rid] = {
            "inference_s": infer_s,
            "padded_shape_hw": [int(img_pad.shape[0]), int(img_pad.shape[1])],
            "output_shape_hwc": list(out_rgba.shape),
            "rss_after_mib": round(mi.rss / (1024**2), 3),
            "peak_wset_mib": round(getattr(mi, "peak_wset", mi.rss) / (1024**2), 3),
            "input_tensor_sha256": hashlib.sha256(img_pad.tobytes() + mask_pad.tobytes()).hexdigest(),
        }

    mi_final = proc.memory_info()
    summary = {
        "status": "ok",
        "python_exe": sys.executable,
        "torch_version": torch.__version__,
        "cuda_available": bool(torch.cuda.is_available()),
        "ckpt_path": str(ckpt_path),
        "ckpt_sha256_verified": verified_sha,
        "model_load_s": model_load_s,
        "rss_before_load_mib": rss_before_load_mib,
        "rss_after_load_mib": rss_after_load_mib,
        "peak_working_set_mib": round(getattr(mi_final, "peak_wset", mi_final.rss) / (1024**2), 3),
        "regions": region_results,
    }
    result_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8")
    return 0


def run_lama_batch_subprocess(
    cases: list[OcclusionCase],
    work_dir: Path,
    seed: int = DEFAULT_SEED,
    ckpt_path: Path = LAMA_CKPT_PATH,
) -> dict[str, Any]:
    """Run LaMa in isolated venv subprocess, passing ONLY masked inputs & masks (never GT)."""
    lama_dir = work_dir / "lama_worker"
    lama_dir.mkdir(parents=True, exist_ok=True)
    if not LAMA_PYTHON.is_file():
        return {"status": "error", "error": f"LaMa python missing: {LAMA_PYTHON}"}

    # Pre-verify checkpoint path & SHA-256 in parent too before spawning
    try:
        verify_lama_checkpoint(ckpt_path)
    except Exception as exc:
        return {"status": "error", "error": f"Checkpoint verification failed: {exc}"}

    items = []
    for c in cases:
        inp_p = lama_dir / f"{c.region_id}_masked_input.png"
        msk_p = lama_dir / f"{c.region_id}_mask.png"
        alp_p = lama_dir / f"{c.region_id}_target_alpha.png"
        out_p = lama_dir / f"{c.region_id}_out_rgba.png"
        save_png(inp_p, c.masked_input_rgba)
        save_png(msk_p, (c.mask.astype(np.uint8) * 255))
        save_png(alp_p, c.orig_alpha)
        items.append(
            {
                "region_id": c.region_id,
                "masked_input_path": str(inp_p),
                "mask_path": str(msk_p),
                "target_alpha_path": str(alp_p),
                "output_rgba_path": str(out_p),
            }
        )

    job_json = lama_dir / "job.json"
    result_json = lama_dir / "result.json"
    job_json.write_text(
        json.dumps({"seed": seed, "ckpt_path": str(ckpt_path), "items": items}, indent=2),
        encoding="utf8",
    )

    cmd = [
        str(LAMA_PYTHON),
        "-X",
        "utf8",
        str(Path(__file__).resolve()),
        "--lama-worker",
        str(job_json),
        str(result_json),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf8", errors="replace")
    (lama_dir / "worker.log").write_text(proc.stdout + "\n" + proc.stderr, encoding="utf8")
    if proc.returncode != 0 or not result_json.is_file():
        return {
            "status": "error",
            "returncode": proc.returncode,
            "error": (proc.stderr or proc.stdout).strip()[-2000:],
        }
    return json.loads(result_json.read_text(encoding="utf8"))


# ---------------------------------------------------------------------------
# Metrics: Color error on common intersection, boundary continuity, integrity
# ---------------------------------------------------------------------------


def _color_metrics(pred_rgb: np.ndarray, gt_rgb: np.ndarray, region_mask: np.ndarray) -> dict[str, Any]:
    n = int(region_mask.sum())
    if n == 0:
        return {"pixels": 0, "mae_rgb": None, "rmse_rgb": None, "psnr_db": None, "delta_e_lab": None, "max_abs_err_rgb": None}
    p = pred_rgb[region_mask].astype(np.float64)
    g = gt_rgb[region_mask].astype(np.float64)
    diff = np.abs(p - g)
    mae = float(diff.mean())
    mse = float(((p - g) ** 2).mean())
    rmse = float(math.sqrt(mse))
    psnr = float(10.0 * math.log10((255.0**2) / mse)) if mse > 0 else float("inf")
    max_err = int(diff.max())

    # CIE76 Delta-E via OpenCV Lab (convert 1xNx3 float32 in [0,1] for accurate L*a*b* range)
    p_lab = cv2.cvtColor(
        (pred_rgb[region_mask].astype(np.float32) / 255.0).reshape(1, n, 3), cv2.COLOR_RGB2Lab
    ).reshape(n, 3)
    g_lab = cv2.cvtColor(
        (gt_rgb[region_mask].astype(np.float32) / 255.0).reshape(1, n, 3), cv2.COLOR_RGB2Lab
    ).reshape(n, 3)
    delta_e = float(np.linalg.norm(p_lab - g_lab, axis=-1).mean())

    return {
        "pixels": n,
        "mae_rgb": round(mae, 3),
        "rmse_rgb": round(rmse, 3),
        "psnr_db": round(psnr, 3) if math.isfinite(psnr) else None,
        "delta_e_lab": round(delta_e, 3),
        "max_abs_err_rgb": max_err,
    }


def _boundary_continuity_metrics(
    pred_rgb: np.ndarray,
    gt_rgb: np.ndarray,
    visible_rgb: np.ndarray,
    visible_donor: np.ndarray,
    eval_region: np.ndarray,
) -> dict[str, Any]:
    """Measure 4-connected seam continuity between filled pixels and adjacent visible donor pixels."""
    h, w = eval_region.shape
    pred_jumps = []
    gt_jumps = []
    grad_diffs = []

    # Check 4-neighbor directions: (dy, dx)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        y0_a, y1_a = max(0, -dy), min(h, h - dy)
        x0_a, x1_a = max(0, -dx), min(w, w - dx)
        y0_b, y1_b = y0_a + dy, y1_a + dy
        x0_b, x1_b = x0_a + dx, x1_a + dx

        pair_mask = eval_region[y0_a:y1_a, x0_a:x1_a] & visible_donor[y0_b:y1_b, x0_b:x1_b]
        if not pair_mask.any():
            continue
        p_in = pred_rgb[y0_a:y1_a, x0_a:x1_a][pair_mask].astype(np.float64)
        g_in = gt_rgb[y0_a:y1_a, x0_a:x1_a][pair_mask].astype(np.float64)
        v_out = visible_rgb[y0_b:y1_b, x0_b:x1_b][pair_mask].astype(np.float64)

        pred_jumps.append(np.abs(p_in - v_out).mean(axis=-1))
        gt_jumps.append(np.abs(g_in - v_out).mean(axis=-1))
        # Signed gradient mismatch across seam: |(p_in - v_out) - (g_in - v_out)| = |p_in - g_in|
        grad_diffs.append(np.abs((p_in - v_out) - (g_in - v_out)).mean(axis=-1))

    if not pred_jumps:
        return {
            "seam_edges": 0,
            "seam_jump_mae_rgb": None,
            "gt_seam_jump_mae_rgb": None,
            "seam_jump_excess_rgb": None,
            "seam_gradient_error_rgb": None,
        }

    pj = np.concatenate(pred_jumps)
    gj = np.concatenate(gt_jumps)
    gd = np.concatenate(grad_diffs)
    return {
        "seam_edges": int(len(pj)),
        "seam_jump_mae_rgb": round(float(pj.mean()), 3),
        "gt_seam_jump_mae_rgb": round(float(gj.mean()), 3),
        "seam_jump_excess_rgb": round(float(pj.mean() - gj.mean()), 3),
        "seam_gradient_error_rgb": round(float(gd.mean()), 3),
    }


def check_outside_mask_and_canvas(
    out_rgba: np.ndarray, orig_rgba: np.ndarray, eval_mask: np.ndarray
) -> dict[str, Any]:
    canvas_ok = out_rgba.shape == orig_rgba.shape
    outside = ~eval_mask.astype(bool)
    changed_px = int(np.any(out_rgba[outside] != orig_rgba[outside], axis=-1).sum()) if canvas_ok else -1
    return {
        "canvas_match": canvas_ok,
        "outside_mask_changed_rgba_pixels": changed_px,
        "integrity_ok": canvas_ok and changed_px == 0,
    }


# ---------------------------------------------------------------------------
# Visual comparison sheets on light and dark backgrounds
# ---------------------------------------------------------------------------


def _load_font(size: int):
    for candidate in ("segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_comparison_sheet(
    records: list[dict[str, Any]],
    images_by_region: dict[str, dict[str, np.ndarray]],
    bg_hex: str,
    fg_hex: str,
    accent_hex: str,
    card_hex: str,
    title: str,
    out_path: Path,
) -> None:
    col_titles = [
        "Đáp án gốc (GT)",
        "Đầu vào đã che",
        "Phản chiếu (M1)",
        "OpenCV Telea",
        "LaMa (big-lama)",
        "Mask & vùng bỏ trống",
    ]
    n_rows = len(records)
    n_cols = len(col_titles)
    left_label_w = 240
    cell_w = 188
    cell_h = 176
    pad = 12
    header_h = 74
    width = left_label_w + n_cols * (cell_w + pad) + pad
    height = header_h + n_rows * (cell_h + pad) + pad

    sheet = Image.new("RGB", (width, height), bg_hex)
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(20)
    f_hdr = _load_font(14)
    f_lbl = _load_font(13)
    f_sub = _load_font(11)

    draw.text((18, 14), title, fill=fg_hex, font=f_title)
    for ci, ct in enumerate(col_titles):
        cx = left_label_w + ci * (cell_w + pad) + cell_w // 2
        draw.text((cx, 48), ct, fill=accent_hex, font=f_hdr, anchor="mt")

    for ri, rec in enumerate(records):
        rid = rec["region_id"]
        imgs = images_by_region[rid]
        x0, y0, x1, y1 = rec["bbox_xyxy"]
        h_img, w_img = rec["canvas_hw"]
        margin = 18
        box = (max(0, x0 - margin), max(0, y0 - margin), min(w_img, x1 + 1 + margin), min(h_img, y1 + 1 + margin))
        top = header_h + ri * (cell_h + pad)

        # Row label block
        draw.rectangle((10, top, left_label_w - 10, top + cell_h), fill=card_hex)
        draw.text((18, top + 8), rid, fill=fg_hex, font=f_lbl)
        draw.text(
            (18, top + 28),
            f"{rec['character']} / {rec['part']} <- {rec['neighbor']}",
            fill=accent_hex,
            font=f_sub,
        )
        draw.text(
            (18, top + 46),
            f"Loại: {rec['texture_class']} · Mask: {rec['mask_pixels']} px",
            fill=fg_hex,
            font=f_sub,
        )
        draw.text(
            (18, top + 64),
            f"Giao chung: {rec['common_intersection_pixels']} px",
            fill=fg_hex,
            font=f_sub,
        )
        m_ref = rec["methods"]["reflection"]
        m_tel = rec["methods"]["telea"]
        m_lam = rec["methods"].get("lama")
        draw.text(
            (18, top + 88),
            f"Refl: MAE={m_ref['common_metrics']['mae_rgb']} · Fill={m_ref['fill_rate']*100:.1f}%",
            fill=fg_hex,
            font=f_sub,
        )
        draw.text(
            (18, top + 106),
            f"Telea: MAE={m_tel['common_metrics']['mae_rgb']} · Fill={m_tel['fill_rate']*100:.1f}%",
            fill=fg_hex,
            font=f_sub,
        )
        if m_lam and m_lam.get("status") == "ok":
            draw.text(
                (18, top + 124),
                f"LaMa: MAE={m_lam['common_metrics']['mae_rgb']} · Fill={m_lam['fill_rate']*100:.1f}%",
                fill=fg_hex,
                font=f_sub,
            )
        else:
            draw.text((18, top + 124), "LaMa: N/A (error)", fill="#ff6b6b", font=f_sub)
        draw.text(
            (18, top + 146),
            f"Grad med={rec['grad_median']} · RGB std={rec['rgb_std']}",
            fill=fg_hex,
            font=f_sub,
        )

        # Build diagnostic mask overlay (cyan = common filled, red = reflection unfilled)
        mask_arr = imgs["mask"]
        refl_unfilled = mask_arr & (~imgs["reflection_filled"])
        diag = imgs["gt"].copy()
        diag[:, :, :3] = (diag[:, :, :3].astype(np.uint16) // 2).astype(np.uint8)
        diag[mask_arr & imgs["reflection_filled"]] = [46, 204, 179, 255]
        diag[refl_unfilled] = [235, 77, 75, 255]

        panels = [
            imgs["gt"],
            imgs["masked"],
            imgs["reflection"],
            imgs["telea"],
            imgs.get("lama", imgs["masked"]),
            diag,
        ]
        for ci, arr in enumerate(panels):
            left = left_label_w + ci * (cell_w + pad)
            draw.rectangle((left, top, left + cell_w, top + cell_h), fill=card_hex)
            crop = Image.fromarray(arr, mode="RGBA").crop(box)
            avail_w, avail_h = cell_w - 10, cell_h - 10
            scale = min(avail_w / max(1, crop.width), avail_h / max(1, crop.height))
            nw, nh = max(1, round(crop.width * scale)), max(1, round(crop.height * scale))
            resized = crop.resize((nw, nh), Image.Resampling.NEAREST)
            px = left + (cell_w - nw) // 2
            py = top + (cell_h - nh) // 2
            sheet.paste(resized, (px, py), resized)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)


# ---------------------------------------------------------------------------
# Full evaluation runner
# ---------------------------------------------------------------------------


def _aggregate_group(records: list[dict[str, Any]], methods: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "region_count": len(records),
        "total_mask_pixels": sum(r["mask_pixels"] for r in records),
        "total_common_pixels": sum(r["common_intersection_pixels"] for r in records),
        "methods": {},
    }
    for m in methods:
        valid = [r for r in records if r["methods"].get(m, {}).get("status") == "ok"]
        if not valid:
            continue
        tot_mask = sum(r["mask_pixels"] for r in valid)
        tot_fill = sum(r["methods"][m]["filled_pixels"] for r in valid)
        tot_unfilled = sum(r["methods"][m]["unfilled_pixels"] for r in valid)
        # Pixel-weighted MAE, RMSE, DeltaE across common intersection
        tot_common = sum(r["methods"][m]["common_metrics"]["pixels"] for r in valid)
        w_mae = (
            sum(
                r["methods"][m]["common_metrics"]["mae_rgb"] * r["methods"][m]["common_metrics"]["pixels"]
                for r in valid
            )
            / tot_common
            if tot_common
            else None
        )
        w_mse = (
            sum(
                (r["methods"][m]["common_metrics"]["rmse_rgb"] ** 2)
                * r["methods"][m]["common_metrics"]["pixels"]
                for r in valid
            )
            / tot_common
            if tot_common
            else None
        )
        w_de = (
            sum(
                r["methods"][m]["common_metrics"]["delta_e_lab"]
                * r["methods"][m]["common_metrics"]["pixels"]
                for r in valid
            )
            / tot_common
            if tot_common
            else None
        )
        w_psnr = float(10.0 * math.log10((255.0**2) / w_mse)) if (w_mse and w_mse > 0) else None
        tot_edges = sum(r["methods"][m]["boundary_common"]["seam_edges"] for r in valid)
        w_seam_jump = (
            sum(
                r["methods"][m]["boundary_common"]["seam_jump_mae_rgb"]
                * r["methods"][m]["boundary_common"]["seam_edges"]
                for r in valid
            )
            / tot_edges
            if tot_edges
            else None
        )
        w_gt_jump = (
            sum(
                r["methods"][m]["boundary_common"]["gt_seam_jump_mae_rgb"]
                * r["methods"][m]["boundary_common"]["seam_edges"]
                for r in valid
            )
            / tot_edges
            if tot_edges
            else None
        )
        w_seam_err = (
            sum(
                r["methods"][m]["boundary_common"]["seam_gradient_error_rgb"]
                * r["methods"][m]["boundary_common"]["seam_edges"]
                for r in valid
            )
            / tot_edges
            if tot_edges
            else None
        )
        tot_inf_s = sum(r["methods"][m]["inference_s"] for r in valid)
        out["methods"][m] = {
            "filled_pixels": tot_fill,
            "unfilled_pixels": tot_unfilled,
            "fill_rate": round(tot_fill / tot_mask, 4) if tot_mask else 0.0,
            "common_weighted_mae_rgb": round(w_mae, 3) if w_mae is not None else None,
            "common_weighted_rmse_rgb": round(math.sqrt(w_mse), 3) if w_mse is not None else None,
            "common_weighted_psnr_db": round(w_psnr, 3) if w_psnr is not None else None,
            "common_weighted_delta_e_lab": round(w_de, 3) if w_de is not None else None,
            "boundary_weighted_seam_jump_rgb": round(w_seam_jump, 3) if w_seam_jump is not None else None,
            "boundary_weighted_gt_jump_rgb": round(w_gt_jump, 3) if w_gt_jump is not None else None,
            "boundary_weighted_grad_err_rgb": round(w_seam_err, 3) if w_seam_err is not None else None,
            "total_inference_s": round(tot_inf_s, 4),
        }
    return out


def run_evaluation(
    m1_run_dir: Path,
    out_dir: Path,
    seed: int = DEFAULT_SEED,
    skip_lama: bool = False,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    t_all = time.perf_counter()

    # Step 1: Recalculate Godot gap counts
    godot_verification = verify_godot_gaps(m1_run_dir)

    # Step 2: Build synthetic occlusion cases & save masks, masked inputs, and separate GT answers
    cases = build_occlusion_cases(m1_run_dir, seed=seed)
    for c in cases:
        m_path = out_dir / "masks" / f"{c.region_id}.png"
        i_path = out_dir / "inputs" / f"{c.region_id}.png"
        g_path = out_dir / "ground_truth" / f"{c.region_id}.png"
        save_png(m_path, c.mask.astype(np.uint8) * 255)
        save_png(i_path, c.masked_input_rgba)
        save_png(g_path, c.gt_rgb_only)
        c.metadata["mask_path"] = m_path.relative_to(ROOT).as_posix()
        c.metadata["masked_input_path"] = i_path.relative_to(ROOT).as_posix()
        c.metadata["gt_answer_path"] = g_path.relative_to(ROOT).as_posix()
        c.metadata["mask_sha256"] = sha256_file(m_path)
        c.metadata["masked_input_sha256"] = sha256_file(i_path)
        c.metadata["gt_answer_sha256"] = sha256_file(g_path)

    # Step 3a: Reflection & Telea in project .venv (measuring RSS per region)
    refl_outputs: dict[str, tuple[np.ndarray, np.ndarray, float, float]] = {}
    telea_outputs: dict[str, tuple[np.ndarray, np.ndarray, float, float]] = {}
    for c in cases:
        out_r, fill_r, dt_r = run_reflection_adapter(
            c.masked_input_rgba, c.mask, c.reflection_limit_px, c.orig_alpha
        )
        rss_r = get_current_rss_mib()
        save_png(out_dir / "outputs" / "reflection" / f"{c.region_id}.png", out_r)
        refl_outputs[c.region_id] = (out_r, fill_r, dt_r, rss_r)

        out_t, fill_t, dt_t = run_telea_adapter(c.masked_input_rgba, c.mask, c.orig_alpha, radius=3)
        rss_t = get_current_rss_mib()
        save_png(out_dir / "outputs" / "telea" / f"{c.region_id}.png", out_t)
        telea_outputs[c.region_id] = (out_t, fill_t, dt_t, rss_t)

    parent_peak_mib = get_peak_working_set_mib()

    # Step 3b: LaMa via isolated subprocess (graceful fallback if error)
    if skip_lama:
        lama_meta: dict[str, Any] = {"status": "skipped", "reason": "--skip-lama flag"}
    else:
        lama_meta = run_lama_batch_subprocess(cases, out_dir, seed=seed)

    lama_ok = lama_meta.get("status") == "ok"
    lama_outputs: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    if lama_ok:
        for c in cases:
            p_out = out_dir / "lama_worker" / f"{c.region_id}_out_rgba.png"
            out_l = load_rgba(p_out)
            save_png(out_dir / "outputs" / "lama" / f"{c.region_id}.png", out_l)
            lama_outputs[c.region_id] = (out_l, c.mask.copy())

    # Step 4: Score all regions on exact common intersection + full filled + boundary continuity
    records: list[dict[str, Any]] = []
    images_by_region: dict[str, dict[str, np.ndarray]] = {}

    for c in cases:
        rid = c.region_id
        out_r, fill_r, dt_r, rss_r = refl_outputs[rid]
        out_t, fill_t, dt_t, rss_t = telea_outputs[rid]
        visible_donor = (c.masked_input_rgba[:, :, 3] == 255) & (~c.mask)

        if lama_ok:
            out_l, fill_l = lama_outputs[rid]
            common_mask = fill_r & fill_t & fill_l
        else:
            out_l, fill_l = None, None
            common_mask = fill_r & fill_t

        gt_rgb = c.gt_rgb_only
        vis_rgb = c.masked_input_rgba[:, :, :3]

        def _pack(name: str, out_rgba: np.ndarray, filled: np.ndarray, inf_s: float, rss_mib: float, peak_mib: float):
            integrity = check_outside_mask_and_canvas(out_rgba, c.orig_rgba_for_scoring, c.mask)
            if not integrity["integrity_ok"]:
                raise RuntimeError(f"Integrity failure on {rid}/{name}: {integrity}")
            n_mask = int(c.mask.sum())
            n_fill = int(filled.sum())
            return {
                "status": "ok",
                "filled_pixels": n_fill,
                "unfilled_pixels": n_mask - n_fill,
                "fill_rate": round(n_fill / n_mask, 4),
                "common_metrics": _color_metrics(out_rgba[:, :, :3], gt_rgb, common_mask),
                "own_filled_metrics": _color_metrics(out_rgba[:, :, :3], gt_rgb, filled),
                "boundary_common": _boundary_continuity_metrics(
                    out_rgba[:, :, :3], gt_rgb, vis_rgb, visible_donor, common_mask
                ),
                "boundary_own_filled": _boundary_continuity_metrics(
                    out_rgba[:, :, :3], gt_rgb, vis_rgb, visible_donor, filled
                ),
                "integrity": integrity,
                "inference_s": round(inf_s, 4),
                "rss_mib": rss_mib,
                "peak_working_set_mib": peak_mib,
            }

        methods_dict: dict[str, Any] = {
            "reflection": _pack("reflection", out_r, fill_r, dt_r, rss_r, parent_peak_mib),
            "telea": _pack("telea", out_t, fill_t, dt_t, rss_t, parent_peak_mib),
        }
        if lama_ok and out_l is not None and fill_l is not None:
            l_reg = lama_meta["regions"][rid]
            methods_dict["lama"] = _pack(
                "lama",
                out_l,
                fill_l,
                l_reg["inference_s"],
                l_reg["rss_after_mib"],
                l_reg["peak_wset_mib"],
            )
            methods_dict["lama"]["padded_shape_hw"] = l_reg["padded_shape_hw"]
        else:
            methods_dict["lama"] = {
                "status": lama_meta.get("status", "error"),
                "error": lama_meta.get("error") or lama_meta.get("reason"),
            }

        rec = {
            **c.metadata,
            "common_intersection_pixels": int(common_mask.sum()),
            "common_intersection_fraction": round(int(common_mask.sum()) / int(c.mask.sum()), 4),
            "methods": methods_dict,
        }
        records.append(rec)

        img_pack: dict[str, np.ndarray] = {
            "gt": c.orig_rgba_for_scoring,
            "masked": c.masked_input_rgba,
            "reflection": out_r,
            "reflection_filled": fill_r,
            "telea": out_t,
            "mask": c.mask,
        }
        if lama_ok and out_l is not None:
            img_pack["lama"] = out_l
        images_by_region[rid] = img_pack

    active_methods = ["reflection", "telea", "lama"] if lama_ok else ["reflection", "telea"]
    aggregates = {
        "overall": _aggregate_group(records, active_methods),
        "by_texture_class": {
            tc: _aggregate_group([r for r in records if r["texture_class"] == tc], active_methods)
            for tc in ("flat", "textured")
        },
        "by_character": {
            ch: _aggregate_group([r for r in records if r["character"] == ch], active_methods)
            for ch in ("front", "crossed")
        },
    }

    # Render light and dark visual comparison sheets
    light_path = out_dir / "comparison_light.png"
    dark_path = out_dir / "comparison_dark.png"
    render_comparison_sheet(
        records,
        images_by_region,
        bg_hex="#eef2f6",
        fg_hex="#15202b",
        accent_hex="#0d6e6e",
        card_hex="#ffffff",
        title="M1-01 Đối chiếu phục dựng che giả (Nền sáng) · Phản chiếu vs OpenCV Telea vs LaMa",
        out_path=light_path,
    )
    render_comparison_sheet(
        records,
        images_by_region,
        bg_hex="#0f1722",
        fg_hex="#eef4fa",
        accent_hex="#67ecd1",
        card_hex="#1d2838",
        title="M1-01 Đối chiếu phục dựng che giả (Nền tối) · Phản chiếu vs OpenCV Telea vs LaMa",
        out_path=dark_path,
    )

    report = {
        "eval_id": out_dir.name,
        "seed": seed,
        "source_m1_run": m1_run_dir.relative_to(ROOT).as_posix()
        if m1_run_dir.is_relative_to(ROOT)
        else str(m1_run_dir),
        "total_elapsed_s": round(time.perf_counter() - t_all, 4),
        "environment": {
            "parent_python": sys.executable,
            "parent_peak_working_set_mib": parent_peak_mib,
            "lama_subprocess": {
                k: v for k, v in lama_meta.items() if k != "regions"
            },
        },
        "godot_gap_verification": godot_verification,
        "occlusion_benchmark": {
            "methods_compared": active_methods,
            "donor_only_protocol": (
                "All 3 methods receive the identical masked RGBA layer (mask zeroed to RGBA=0 before "
                "any padding/erosion/inpainting). Transparent exterior (alpha<255) is marked unknown "
                "for Telea and LaMa so extrapolation comes strictly from the visible donor pixels "
                "(no black background bleed, no occluder leakage). Outputs are composited strictly "
                "inside eval_mask, preserving 0 changed RGBA pixels outside eval_mask."
            ),
            "aggregates": aggregates,
            "regions": records,
        },
        "artifacts": {
            "comparison_light": light_path.relative_to(ROOT).as_posix(),
            "comparison_dark": dark_path.relative_to(ROOT).as_posix(),
        },
    }

    json_path = out_dir / "evaluation.json"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="M1-01 recovery quality evaluation")
    parser.add_argument("--m1-run", type=Path, default=DEFAULT_M1_RUN)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--skip-lama", action="store_true")
    parser.add_argument("--lama-worker", nargs=2, metavar=("JOB_JSON", "RESULT_JSON"))
    args = parser.parse_args()

    if args.lama_worker:
        return _run_lama_worker(Path(args.lama_worker[0]), Path(args.lama_worker[1]))

    out_dir = args.out
    if out_dir is None:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        out_dir = ROOT / "runs" / "m1-eval" / stamp
    else:
        out_dir = out_dir.resolve()

    report = run_evaluation(args.m1_run.resolve(), out_dir, seed=args.seed, skip_lama=args.skip_lama)
    gv = report["godot_gap_verification"]
    ov = report["occlusion_benchmark"]["aggregates"]["overall"]
    print(f"EVAL_OUT: {out_dir}")
    print(
        f"GODOT_EXACT_MATCH: {gv['exact_match']} "
        f"front_near={gv['characters']['front']['grand_totals']['near_before']}->{gv['characters']['front']['grand_totals']['near_after']} "
        f"crossed_near={gv['characters']['crossed']['grand_totals']['near_before']}->{gv['characters']['crossed']['grand_totals']['near_after']}"
    )
    for m, stats in ov["methods"].items():
        print(
            f"METHOD {m:10s}: fill={stats['fill_rate']*100:5.1f}% "
            f"unfilled={stats['unfilled_pixels']:4d} "
            f"common_MAE={stats['common_weighted_mae_rgb']:6.3f} "
            f"PSNR={stats['common_weighted_psnr_db']:6.3f} "
            f"dE={stats['common_weighted_delta_e_lab']:6.3f} "
            f"seam_err={stats['boundary_weighted_grad_err_rgb']:6.3f} "
            f"infer_s={stats['total_inference_s']:.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
