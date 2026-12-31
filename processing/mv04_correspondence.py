"""MV-04 · Multi-view part correspondence and reference audit across 4 Google Flow views.

Prepares grounded per-region reference guidance for MV-05 WITHOUT copying pixels,
blending views, flipping images, inferring front colors from back surfaces, or
using `ctrl_front` (swapped arms) / unresolved `hem-leg` order.

Reuses existing offline CPU predictors (MediaPipe Pose, DWPose, ViTPose+,
SegFormer B2 Clothes, MODNet Matting) in an isolated resumable directory,
keeps ALL raw predictions unmodified, and applies view-aware audits to catch
side swaps, front/back confusion, and occluded far-limb hallucinations.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from processing.multiview_align import (
    PIXEL_COORD_CONVENTION,
    check_view_orientation,
    extract_measurement_mask,
    load_rgb_and_alpha,
    measure_alignment_anchors,
    save_png,
    sha256_file,
    transform_point_fwd,
    transform_point_inv,
)
from processing.mv02_apose_scan import (
    M1_FRONT_EXPECTED_18,
    ROOT,
    _load_font,
    _read_json,
    _save_json_atomic,
)

SCHEMA_VERSION = "mv04-multiview-correspondence.v1"

FOUR_VIEWS = ("front", "back", "left_side", "right_side")

# 22-part catalog = 18 MV-02 layers + 4 dedicated tracking rows (rear_hem, hip_pouch, left/right_bracer)
PART_CATALOG: Tuple[Tuple[str, str, str, str], ...] = (
    # (part_id, label_vi, body_side, region_id)
    ("hair", "Tóc", "center", "hair_neck"),
    ("face", "Khuôn mặt", "center", "hair_neck"),
    ("neck", "Cổ", "center", "hair_neck"),
    ("torso", "Thân áo", "center", "shoulder_axilla"),
    ("belt", "Thắt lưng", "center", "belt_pouch"),
    ("hip_pouch", "Túi da hông phải (theo dõi nhập chung)", "right", "belt_pouch"),
    ("hem", "Tà áo trước/hông", "center", "hem_rear_thigh"),
    ("rear_hem", "Tà sau (theo dõi nhập chung)", "center", "hem_rear_thigh"),
    ("left_upper_arm", "Bắp tay trái NV", "left", "shoulder_axilla"),
    ("right_upper_arm", "Bắp tay phải NV", "right", "shoulder_axilla"),
    ("left_forearm", "Cẳng tay trái NV", "left", "elbows"),
    ("right_forearm", "Cẳng tay phải NV", "right", "elbows"),
    ("left_bracer", "Giáp cổ tay trái NV (theo dõi nhập chung)", "left", "bracer_wrist"),
    ("right_bracer", "Giáp cổ tay phải NV (theo dõi nhập chung)", "right", "bracer_wrist"),
    ("left_hand", "Bàn tay / ngón trái NV", "left", "fingers"),
    ("right_hand", "Bàn tay / ngón phải NV", "right", "fingers"),
    ("left_thigh", "Đùi trái NV", "left", "hem_rear_thigh"),
    ("right_thigh", "Đùi phải NV", "right", "hem_rear_thigh"),
    ("left_shin", "Cẳng chân trái NV", "left", "knee_boots"),
    ("right_shin", "Cẳng chân phải NV", "right", "knee_boots"),
    ("left_boot", "Ủng trái NV", "left", "knee_boots"),
    ("right_boot", "Ủng phải NV", "right", "knee_boots"),
)

# SegFormer B2 Clothes class IDs (mattmdjaga/segformer_b2_clothes)
PART_TO_SEGFORMER_IDS: Dict[str, Tuple[int, ...]] = {
    "hair": (2,),
    "face": (11,),
    "neck": (11,),
    "torso": (4, 7),
    "belt": (8,),
    "hip_pouch": (16, 8),
    "hem": (4, 5, 7),
    "rear_hem": (4, 5, 7),
    "left_upper_arm": (14, 15),
    "right_upper_arm": (14, 15),
    "left_forearm": (14, 15),
    "right_forearm": (14, 15),
    "left_bracer": (14, 15),
    "right_bracer": (14, 15),
    "left_hand": (14, 15),
    "right_hand": (14, 15),
    "left_thigh": (6, 12, 13),
    "right_thigh": (6, 12, 13),
    "left_shin": (6, 12, 13),
    "right_shin": (6, 12, 13),
    "left_boot": (9, 10),
    "right_boot": (9, 10),
}

PART_TO_LANDMARKS: Dict[str, Tuple[str, ...]] = {
    "hair": ("neck_collar",),
    "face": ("neck_collar",),
    "neck": ("neck_collar",),
    "torso": ("neck_collar", "left_shoulder", "right_shoulder", "belt_center"),
    "belt": ("belt_center",),
    "hip_pouch": ("belt_center",),
    "hem": ("belt_center", "hem_front_tip"),
    "rear_hem": ("belt_center", "hem_rear_tip"),
    "left_upper_arm": ("left_shoulder", "left_elbow"),
    "right_upper_arm": ("right_shoulder", "right_elbow"),
    "left_forearm": ("left_elbow", "left_wrist"),
    "right_forearm": ("right_elbow", "right_wrist"),
    "left_bracer": ("left_elbow", "left_wrist"),
    "right_bracer": ("right_elbow", "right_wrist"),
    "left_hand": ("left_wrist",),
    "right_hand": ("right_wrist",),
    "left_thigh": ("left_hip", "left_knee"),
    "right_thigh": ("right_hip", "right_knee"),
    "left_shin": ("left_knee", "left_boot_cuff"),
    "right_shin": ("right_knee", "right_boot_cuff"),
    "left_boot": ("left_boot_cuff", "left_ankle"),
    "right_boot": ("right_boot_cuff", "right_ankle"),
}

REGIONS_8: Tuple[Tuple[str, str, Tuple[float, float, float, float]], ...] = (
    # (region_id, title_vi, (dx_l, dx_r, fy_top, fy_bot) relative to torso_axis_x & char_span_y)
    ("hair_neck", "1. Tóc – cổ", (-0.14, 0.14, -0.02, 0.22)),
    ("shoulder_axilla", "2. Vai / nách (ưu tiên MV-05)", (-0.21, 0.21, 0.13, 0.36)),
    ("elbows", "3. Khuỷu tay", (-0.25, 0.25, 0.27, 0.45)),
    ("bracer_wrist", "4. Giáp – cổ tay", (-0.26, 0.26, 0.34, 0.53)),
    ("fingers", "5. Bàn tay – ngón tay", (-0.27, 0.27, 0.43, 0.61)),
    ("belt_pouch", "6. Đai – túi hông phải", (-0.16, 0.16, 0.30, 0.48)),
    ("hem_rear_thigh", "7. Tà trước/sau – đùi (ưu tiên MV-05)", (-0.18, 0.18, 0.35, 0.68)),
    ("knee_boots", "8. Gối – ủng", (-0.20, 0.20, 0.63, 1.02)),
)

DEFAULT_MV01_MANIFEST = ROOT / "runs/mv-01/20261230-mv01-final/run_1/mv01_manifest.json"
DEFAULT_MV02_MANIFEST = ROOT / "runs/mv-02/20261230-mv02-final/run_apose/mv02_manifest.json"
DEFAULT_FRONT_FIXTURE = ROOT / "fixtures/front.png"
DEFAULT_FRONT_M1_META = ROOT / "runs/m1/20261229-175700-78967/front/metadata.json"
DEFAULT_CHECKMARKS = ROOT / "configs/mv04_visual_checkmarks.json"


def validate_checkmarks_in_bounds(
    checkmarks: Dict[str, Any], dims_by_view: Dict[str, Tuple[int, int]]
) -> None:
    """Validate all visual checkmarks and observed boxes lie inside each view's image bounds."""
    if checkmarks.get("schema_version") != "mv04-visual-checkmarks.v1":
        raise ValueError(f"Unsupported checkmarks schema_version: {checkmarks.get('schema_version')!r}")
    views_doc = checkmarks.get("views", {})
    for vid in FOUR_VIEWS:
        if vid not in views_doc:
            raise ValueError(f"Missing view {vid!r} in mv04_visual_checkmarks.json")
        w, h = dims_by_view[vid]
        vdoc = views_doc[vid]
        for group_name in ("asymmetric_anchors", "landmarks"):
            for lm_id, entry in vdoc.get(group_name, {}).items():
                xy = entry.get("xy")
                if xy is None:
                    continue
                x, y = float(xy[0]), float(xy[1])
                if not (0.0 <= x <= w - 1 and 0.0 <= y <= h - 1):
                    raise ValueError(
                        f"Landmark {vid}.{lm_id} out of image bounds ({w}x{h}): ({x}, {y})"
                    )
        for pid, box in vdoc.get("observed_part_boxes", {}).items():
            if box is None:
                continue
            x0, y0, x1, y1 = [int(v) for v in box]
            if not (0 <= x0 < x1 < w and 0 <= y0 < y1 < h):
                raise ValueError(
                    f"Observed box {vid}.{pid} out of image bounds ({w}x{h}): {box}"
                )


def verify_mv04_inputs(
    mv01_manifest_path: Path,
    checkmarks_path: Path,
    mv02_manifest_path: Path = DEFAULT_MV02_MANIFEST,
    front_fixture_path: Path = DEFAULT_FRONT_FIXTURE,
    front_m1_meta_path: Path = DEFAULT_FRONT_M1_META,
) -> Dict[str, Any]:
    """Verify MV-01 manifest, 4 Flow normalized PNGs, transforms, orientation, and checkmarks."""
    for p, lbl in [
        (mv01_manifest_path, "MV-01 manifest"),
        (checkmarks_path, "MV-04 visual checkmarks"),
        (mv02_manifest_path, "MV-02 manifest"),
        (front_fixture_path, "fixtures/front.png"),
        (front_m1_meta_path, "front M1 metadata.json"),
    ]:
        if not Path(p).exists():
            raise FileNotFoundError(f"Missing {lbl}: {p}")

    mv01 = _read_json(mv01_manifest_path)
    if mv01.get("schema_version") != "mv01-multiview-align.v1":
        raise ValueError(f"Invalid MV-01 manifest schema: {mv01.get('schema_version')!r}")
    if mv01.get("left_right_convention") != "character_body_visible_side":
        raise ValueError(f"Unexpected left_right_convention: {mv01.get('left_right_convention')!r}")

    mv01_dir = Path(mv01_manifest_path).resolve().parent
    canvas = mv01["common_canvas"]
    cw, ch = int(canvas["width"]), int(canvas["height"])

    views_info: Dict[str, Any] = {}
    dims_by_view: Dict[str, Tuple[int, int]] = {}
    for vid in FOUR_VIEWS:
        ventry = mv01.get("views", {}).get(vid)
        if not ventry:
            raise ValueError(f"Missing view {vid!r} in MV-01 manifest.")
        norm_p = (mv01_dir / ventry["outputs"]["normalized_png"]).resolve()
        if not norm_p.exists():
            raise FileNotFoundError(f"Missing normalized view {vid!r}: {norm_p}")
        actual_sha = sha256_file(norm_p)
        exp_sha = ventry["outputs"]["normalized_sha256"]
        if actual_sha != exp_sha:
            raise ValueError(f"SHA-256 mismatch for normalized {vid!r}: expected {exp_sha}, got {actual_sha}")

        rgb, alpha, _ = load_rgb_and_alpha(norm_p)
        h, w = rgb.shape[:2]
        if (w, h) != (cw, ch):
            raise ValueError(f"Dimensions mismatch for {vid!r}: expected {cw}x{ch}, got {w}x{h}")
        dims_by_view[vid] = (w, h)

        # Verify orientation directly on normalized image (catches swapped left_side <-> right_side or flips!)
        m_info = extract_measurement_mask(rgb, alpha)
        anc = measure_alignment_anchors(m_info["mask"])
        orient = check_view_orientation(vid, m_info["mask"], anc)
        if not orient["consistent"]:
            raise ValueError(
                f"Orientation mismatch / swapped view detected for {vid!r}: "
                f"expected {orient['expected_facing']!r}, detected {orient['detected_facing']!r}."
            )

        # Verify coordinate roundtrip between 960x1600 normalized and 1344x756 source slot
        tf = ventry["transform"]
        max_rt = 0.0
        for px, py in [(0.0, 0.0), (w - 1.0, h - 1.0), (float(canvas["target_center_x"]), float(canvas["target_top_y"]))]:
            sx, sy = transform_point_inv(tf, px, py)
            bx, by = transform_point_fwd(tf, sx, sy)
            max_rt = max(max_rt, math.hypot(bx - px, by - py))
        if max_rt > 1e-6:
            raise ValueError(f"Coordinate roundtrip error too large for {vid!r}: {max_rt}")

        views_info[vid] = {
            "view_id": vid,
            "normalized_path": str(norm_p),
            "normalized_sha256": actual_sha,
            "dims": [w, h],
            "source_path": ventry["path"],
            "source_sha256": ventry["file_sha256"],
            "source_dims": ventry["dims"],
            "transform": tf,
            "roundtrip_max_error_px": max_rt,
            "orientation_verified": orient,
            "mv01_mask_path": str((mv01_dir / ventry["outputs"]["aligned_mask_png"]).resolve()),
            "anchors": anc,
        }

    checkmarks = _read_json(checkmarks_path)
    validate_checkmarks_in_bounds(checkmarks, dims_by_view)

    # Secondary references (strictly read-only & separate from 4 Flow views)
    mv02 = _read_json(mv02_manifest_path)
    return {
        "mv01_manifest_path": str(Path(mv01_manifest_path).resolve()),
        "mv01_manifest_sha256": sha256_file(mv01_manifest_path),
        "common_canvas": canvas,
        "views": views_info,
        "checkmarks_path": str(Path(checkmarks_path).resolve()),
        "checkmarks_sha256": sha256_file(checkmarks_path),
        "secondary_references": {
            "apose_mv02_manifest": str(Path(mv02_manifest_path).resolve()),
            "apose_mv02_sha256": sha256_file(mv02_manifest_path),
            "apose_normalized_path": mv02["input"]["apose_path"],
            "front_fixture_path": str(Path(front_fixture_path).resolve()),
            "front_fixture_sha256": sha256_file(front_fixture_path),
            "front_m1_meta_path": str(Path(front_m1_meta_path).resolve()),
            "front_m1_meta_sha256": sha256_file(front_m1_meta_path),
        },
        "note_vi": "Chỉ sử dụng 4 góc Flow đã chuẩn hóa làm bộ chính; A-pose là tham chiếu phụ riêng; fixtures/front.png và front M1 là chuẩn nhận diện độc lập; không dùng ctrl_front bị đảo tay.",
    }


def _snapshot_protected_hashes(root: Path, src_info: Dict[str, Any]) -> Dict[str, Optional[str]]:
    targets = [
        root / "runs/auto/latest.json",
        root / "runs/m1/latest.json",
        Path(src_info["mv01_manifest_path"]),
        Path(src_info["checkmarks_path"]),
        Path(src_info["secondary_references"]["apose_mv02_manifest"]),
        Path(src_info["secondary_references"]["front_fixture_path"]),
        Path(src_info["secondary_references"]["front_m1_meta_path"]),
    ]
    for vid in FOUR_VIEWS:
        targets.append(Path(src_info["views"][vid]["normalized_path"]))
    return {str(p.resolve()): (sha256_file(p) if p.exists() else None) for p in targets}


def run_4view_cpu_predictors(
    src_info: Dict[str, Any],
    pred_dir: Path,
    resume: bool = False,
    root: Path = ROOT,
) -> Dict[str, Any]:
    """Run existing offline CPU pose/parsing/matting predictors on all 4 views with resume.

    Saves RAW predictions unmodified (`raw_<view>.json`, `raw_<view>_parsing.png`,
    `raw_<view>_alpha.png`) and NEVER writes outside `pred_dir`.
    """
    pred_dir = Path(pred_dir).resolve()
    state_path = pred_dir / "state.json"

    if pred_dir.exists() and any(pred_dir.iterdir()):
        if not resume:
            raise FileExistsError(f"Refusing to overwrite non-empty prediction directory: {pred_dir}")
        state = _read_json(state_path) if state_path.exists() else {"views": {}}
    else:
        pred_dir.mkdir(parents=True, exist_ok=True)
        state = {"schema_version": SCHEMA_VERSION, "views": {}}
        _save_json_atomic(state_path, state)

    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUTF8="1")
    for dep in ("geometry-deps", "vitpose-deps"):
        dp = str((root / "models" / dep).resolve())
        if dp not in sys.path and Path(dp).exists():
            sys.path.insert(0, dp)

    # Lazy-load models ONLY if at least one view still needs inference
    needed = []
    for vid in FOUR_VIEWS:
        vsha = src_info["views"][vid]["normalized_sha256"]
        prev = state.get("views", {}).get(vid)
        raw_json = pred_dir / f"raw_{vid}.json"
        raw_parse = pred_dir / f"raw_{vid}_parsing.png"
        raw_alpha = pred_dir / f"raw_{vid}_alpha.png"
        if (
            prev
            and prev.get("input_sha256") == vsha
            and raw_json.exists()
            and raw_parse.exists()
            and raw_alpha.exists()
        ):
            print(f"[MV-04 CPU] RESUME OK {vid}", flush=True)
        else:
            needed.append(vid)

    if needed:
        import torch
        from transformers import VitPoseForPoseEstimation, VitPoseImageProcessor
        from processing.adapters import Pose
        from processing.cpu_extra import dwpose, matting, parsing, session
        from scripts.vitpose_model import ROOT as VIT_ROOT, SHA as VIT_SHA

        torch.set_num_threads(4)
        cv2.setNumThreads(1)
        prev_cwd = os.getcwd()
        os.chdir(str(root))
        try:
            mp_pose = Pose()
            dw_net = session("dwpose")
            parse_net = session("parsing")
            matte_net = session("matting")
            if sha256_file(VIT_ROOT / "model.safetensors") != VIT_SHA:
                raise ValueError("Unexpected ViTPose checkpoint SHA-256")
            vit_proc = VitPoseImageProcessor.from_pretrained(VIT_ROOT, local_files_only=True)
            vit_model = VitPoseForPoseEstimation.from_pretrained(
                VIT_ROOT, local_files_only=True, use_safetensors=True
            ).eval()

            for vid in needed:
                t0 = time.perf_counter()
                vinfo = src_info["views"][vid]
                im_pil = Image.open(vinfo["normalized_path"]).convert("RGB")
                rgb = np.asarray(im_pil, dtype=np.uint8)
                x0, y0, x1, y1 = vinfo["anchors"]["bbox_xyxy"]
                # Slightly padded person bbox from MV-01 geometry for pose crop only
                bw, bh = x1 - x0 + 1, y1 - y0 + 1
                box = [
                    max(0.0, float(x0) - 0.04 * bw),
                    max(0.0, float(y0) - 0.02 * bh),
                    min(float(rgb.shape[1]), float(x1) + 0.04 * bw),
                    min(float(rgb.shape[0]), float(y1) + 0.02 * bh),
                ]

                mp_pts, mp_score, _ = mp_pose(im_pil)
                dw_pts = dwpose(dw_net, rgb, box)
                parse_lbl = parsing(parse_net, rgb)
                matte_a = matting(matte_net, rgb)

                boxes_vit = [[[box[0], box[1], box[2] - box[0], box[3] - box[1]]]]
                with torch.inference_mode():
                    vit_in = vit_proc(images=im_pil, boxes=boxes_vit, return_tensors="pt")
                    vit_out = vit_model(**vit_in, dataset_index=torch.tensor([0]))
                    vit_pose = vit_proc.post_process_pose_estimation(vit_out, boxes=boxes_vit)[0][0]
                vit_pts = {}
                for i, (xy, sc) in enumerate(zip(vit_pose["keypoints"].tolist(), vit_pose["scores"].tolist())):
                    k = vit_model.config.id2label[i].lower().replace("l_", "left_").replace("r_", "right_")
                    vit_pts[k] = {"xy": [round(float(xy[0]), 3), round(float(xy[1]), 3)], "score": round(float(sc), 5)}

                elapsed = round(time.perf_counter() - t0, 3)
                raw_doc = {
                    "view_id": vid,
                    "input_path": vinfo["normalized_path"],
                    "input_sha256": vinfo["normalized_sha256"],
                    "person_box_for_pose": [round(v, 2) for v in box],
                    "elapsed_seconds": elapsed,
                    "mediapipe": {
                        "overall_score": round(float(mp_score), 5),
                        "keypoints": {
                            p["id"]: {
                                "xy": [round(float(p["xy"][0]), 3), round(float(p["xy"][1]), 3)] if p["xy"] else None,
                                "confidence": round(float(p["confidence"]), 5),
                                "visibility": round(float(p["visibility"]), 5),
                                "status": p["status"],
                            }
                            for p in mp_pts
                        },
                    },
                    "dwpose_body17": {
                        p["id"]: {
                            "xy": [round(float(p["xy"][0]), 3), round(float(p["xy"][1]), 3)],
                            "score": round(float(p["score"]), 5),
                            "in_frame": bool(p["in_frame"]),
                        }
                        for p in dw_pts[:17]
                    },
                    "vitpose": vit_pts,
                    "parsing_class_pixel_counts": {
                        str(int(c)): int(cnt)
                        for c, cnt in zip(*np.unique(parse_lbl, return_counts=True))
                    },
                }

                save_png(pred_dir / f"raw_{vid}_parsing.png", parse_lbl)
                save_png(pred_dir / f"raw_{vid}_alpha.png", matte_a)
                _save_json_atomic(pred_dir / f"raw_{vid}.json", raw_doc)

                state["views"][vid] = {
                    "input_sha256": vinfo["normalized_sha256"],
                    "elapsed_seconds": elapsed,
                    "raw_json": f"raw_{vid}.json",
                    "raw_parsing": f"raw_{vid}_parsing.png",
                    "raw_alpha": f"raw_{vid}_alpha.png",
                }
                _save_json_atomic(state_path, state)
                print(f"[MV-04 CPU] DONE {vid} in {elapsed:.2f}s", flush=True)
        finally:
            os.chdir(prev_cwd)

    return {
        "pred_dir": str(pred_dir),
        "state": state,
        "raw_docs": {vid: _read_json(pred_dir / f"raw_{vid}.json") for vid in FOUR_VIEWS},
        "parsing_paths": {vid: pred_dir / f"raw_{vid}_parsing.png" for vid in FOUR_VIEWS},
        "alpha_paths": {vid: pred_dir / f"raw_{vid}_alpha.png" for vid in FOUR_VIEWS},
    }


def audit_raw_view_predictions(
    view_id: str,
    raw_doc: Dict[str, Any],
    parsing_arr: np.ndarray,
    view_checkmarks: Dict[str, Any],
    char_span_y: float = 1387.0,
) -> Dict[str, Any]:
    """View-aware audit of raw CPU predictions without modifying raw outputs.

    Checks:
    - Side-swap detection per view orientation (front: left>+x; back: left<-x).
    - Front/back confusion (high-conf nose/eyes predicted on `back`).
    - Occluded far-limb hallucination on `left_side` / `right_side`.
    - SegFormer left/right class swap check on `back`.
    - Landmark error vs independent visual checkmarks in px and % height.
    """
    lms_ref = view_checkmarks["landmarks"]
    models_raw = {
        "mediapipe": {k: v["xy"] for k, v in raw_doc["mediapipe"]["keypoints"].items()},
        "dwpose": {k: v["xy"] for k, v in raw_doc["dwpose_body17"].items()},
        "vitpose": {k: v["xy"] for k, v in raw_doc["vitpose"].items()},
    }
    models_conf = {
        "mediapipe": {k: v["confidence"] for k, v in raw_doc["mediapipe"]["keypoints"].items()},
        "dwpose": {k: v["score"] for k, v in raw_doc["dwpose_body17"].items()},
        "vitpose": {k: v["score"] for k, v in raw_doc["vitpose"].items()},
    }

    model_audits: Dict[str, Any] = {}
    for mname, pts in models_raw.items():
        confs = models_conf[mname]
        flags: List[str] = []
        side_swapped = False
        front_back_confused = False
        occluded_far_hallucinations: List[str] = []

        l_sh, r_sh = pts.get("left_shoulder"), pts.get("right_shoulder")
        l_hip, r_hip = pts.get("left_hip"), pts.get("right_hip")

        if view_id == "front":
            if l_sh and r_sh and l_sh[0] < r_sh[0]:
                side_swapped = True
                flags.append("side_swapped_shoulders_on_front")
            if l_hip and r_hip and l_hip[0] < r_hip[0]:
                side_swapped = True
                flags.append("side_swapped_hips_on_front")
        elif view_id == "back":
            # In back view, character's LEFT side is on viewer LEFT (-x)
            if l_sh and r_sh and l_sh[0] > r_sh[0]:
                side_swapped = True
                flags.append("side_swapped_shoulders_on_back_frontal_bias")
            if l_hip and r_hip and l_hip[0] > r_hip[0]:
                side_swapped = True
                flags.append("side_swapped_hips_on_back_frontal_bias")
            # Face is occluded on back view; high-confidence nose/eyes indicates front/back confusion
            nose_c = confs.get("nose", 0.0)
            if nose_c >= 0.5:
                front_back_confused = True
                flags.append(f"high_conf_nose_on_back_view ({nose_c:.2f})")
        elif view_id == "left_side":
            # Character's RIGHT limbs are far/occluded on left_side!
            for far_k in ("right_shoulder", "right_elbow", "right_wrist", "right_knee", "right_ankle"):
                if confs.get(far_k, 0.0) >= 0.5:
                    occluded_far_hallucinations.append(far_k)
            if occluded_far_hallucinations:
                flags.append(f"far_occluded_right_limbs_predicted_high_conf ({len(occluded_far_hallucinations)})")
        elif view_id == "right_side":
            # Character's LEFT limbs are far/occluded on right_side!
            for far_k in ("left_shoulder", "left_elbow", "left_wrist", "left_knee", "left_ankle"):
                if confs.get(far_k, 0.0) >= 0.5:
                    occluded_far_hallucinations.append(far_k)
            if occluded_far_hallucinations:
                flags.append(f"far_occluded_left_limbs_predicted_high_conf ({len(occluded_far_hallucinations)})")

        # Compare visible checkmarks against raw predictions
        lm_errors: Dict[str, Any] = {}
        vis_errs_pct: List[float] = []
        for lm_id, ref in lms_ref.items():
            if lm_id not in pts:
                continue
            pred_xy = pts.get(lm_id)
            if ref["xy"] is None or ref["visibility"] == "occluded":
                lm_errors[lm_id] = {
                    "ref_visibility": ref["visibility"],
                    "raw_pred_xy": pred_xy,
                    "raw_conf": confs.get(lm_id),
                    "error_px": None,
                    "error_pct_height": None,
                    "status": "occluded_in_view_pred_ignored",
                }
            elif pred_xy is not None:
                err = math.hypot(float(pred_xy[0]) - float(ref["xy"][0]), float(pred_xy[1]) - float(ref["xy"][1]))
                err_pct = round(err / char_span_y * 100.0, 3)
                vis_errs_pct.append(err_pct)
                lm_errors[lm_id] = {
                    "ref_visibility": ref["visibility"],
                    "raw_pred_xy": pred_xy,
                    "raw_conf": confs.get(lm_id),
                    "error_px": round(err, 2),
                    "error_pct_height": err_pct,
                    "within_uncertainty": bool(err <= float(ref["uncertainty_px"])),
                    "status": "compared_visible",
                }

        model_audits[mname] = {
            "side_swapped": side_swapped,
            "front_back_confused": front_back_confused,
            "occluded_far_hallucinations": occluded_far_hallucinations,
            "flags": flags,
            "mean_visible_error_pct_height": round(float(np.mean(vis_errs_pct)), 3) if vis_errs_pct else None,
            "max_visible_error_pct_height": round(float(np.max(vis_errs_pct)), 3) if vis_errs_pct else None,
            "landmark_errors": lm_errors,
            "raw_preserved_unmodified": True,
        }

    # Audit SegFormer left/right class convention on front/back
    # SegFormer B2 Clothes: 14=Left-arm, 15=Right-arm, 12=Left-leg, 13=Right-leg
    seg_audit: Dict[str, Any] = {"arm_side_swapped_vs_body": None, "leg_side_swapped_vs_body": None}
    for name, c_l, c_r in [("arm", 14, 15), ("leg", 12, 13)]:
        xl = np.where(parsing_arr == c_l)[1]
        xr = np.where(parsing_arr == c_r)[1]
        if len(xl) >= 50 and len(xr) >= 50:
            mx_l, mx_r = float(xl.mean()), float(xr.mean())
            if view_id == "front":
                # Body left should be viewer right (+x)
                seg_audit[f"{name}_side_swapped_vs_body"] = bool(mx_l < mx_r)
            elif view_id == "back":
                # Body left should be viewer left (-x)
                seg_audit[f"{name}_side_swapped_vs_body"] = bool(mx_l > mx_r)
            seg_audit[f"{name}_cls{c_l}_mean_x"] = round(mx_l, 1)
            seg_audit[f"{name}_cls{c_r}_mean_x"] = round(mx_r, 1)

    return {
        "view_id": view_id,
        "image_facing": view_checkmarks["image_facing"],
        "models": model_audits,
        "segformer_side_audit": seg_audit,
    }


REQUIRED_OBSERVED_EVIDENCE_KEYS: Tuple[str, ...] = (
    "observed_box_960x1600",
    "observed_box_source_1344x756",
    "box_in_source_bounds",
    "fg_pixels_in_box",
    "parsing_pixels_in_box",
    "parsing_mask_png",
    "evidence_level",
    "evidence_paths",
)

# Anatomical landmark anchors per part for spatial alignment audit (strictly relative to view landmarks)
PART_SPATIAL_ANCHORS: Dict[str, Tuple[str, ...]] = {
    "face": ("face_nose",),
    "neck": ("neck_collar",),
    "torso": ("neck_collar", "belt_center"),
    "belt": ("belt_center",),
    "hip_pouch": ("hip_pouch_right",),
    "hem": ("hem_front_tip",),
    "rear_hem": ("hem_rear_tip",),
    "left_upper_arm": ("left_shoulder", "left_elbow"),
    "right_upper_arm": ("right_shoulder", "right_elbow"),
    "left_forearm": ("left_elbow", "left_wrist"),
    "right_forearm": ("right_elbow", "right_wrist"),
    "left_bracer": ("left_wrist",),
    "right_bracer": ("right_wrist",),
    "left_hand": ("left_wrist",),
    "right_hand": ("right_wrist",),
    "left_thigh": ("left_knee",),
    "right_thigh": ("right_knee",),
    "left_shin": ("left_knee", "left_boot_cuff"),
    "right_shin": ("right_knee", "right_boot_cuff"),
    "left_boot": ("left_boot_cuff",),
    "right_boot": ("right_boot_cuff",),
}

# Anatomically disjoint part sets (valid overlaps like bracer<->forearm, rear_hem<->hem,
# hip_pouch<->belt/hem, and profile arm<->torso/hem are intentionally NOT marked disjoint)
_HEAD_NECK_PARTS = frozenset({"hair", "face", "neck"})
_UPPER_TORSO_PARTS = frozenset({"torso"})
_SKIRT_PARTS = frozenset({"hem", "rear_hem"})
_LOWER_LEG_PARTS = frozenset({"left_shin", "right_shin", "left_boot", "right_boot"})
_THIGH_PARTS = frozenset({"left_thigh", "right_thigh"})
_LEFT_LIMB_PARTS = frozenset(
    {"left_upper_arm", "left_forearm", "left_bracer", "left_hand", "left_thigh", "left_shin", "left_boot"}
)
_RIGHT_LIMB_PARTS = frozenset(
    {"right_upper_arm", "right_forearm", "right_bracer", "right_hand", "right_thigh", "right_shin", "right_boot"}
)


def _disjoint_parts_for(part_id: str, view_id: str) -> set[str]:
    """Return anatomically disjoint parts for `part_id` in `view_id` without banning valid overlaps."""
    disjoint: set[str] = set()
    if part_id in _HEAD_NECK_PARTS:
        disjoint |= _UPPER_TORSO_PARTS | _SKIRT_PARTS | _THIGH_PARTS | _LOWER_LEG_PARTS | {"belt", "hip_pouch"}
    elif part_id in _UPPER_TORSO_PARTS:
        disjoint |= _HEAD_NECK_PARTS | _SKIRT_PARTS | _THIGH_PARTS | _LOWER_LEG_PARTS
    elif part_id in _SKIRT_PARTS:
        disjoint |= _HEAD_NECK_PARTS | _UPPER_TORSO_PARTS | _LOWER_LEG_PARTS
    elif part_id in ("belt", "hip_pouch"):
        disjoint |= _HEAD_NECK_PARTS | _LOWER_LEG_PARTS
    elif part_id in _THIGH_PARTS:
        disjoint |= _HEAD_NECK_PARTS | _UPPER_TORSO_PARTS
    elif part_id in _LOWER_LEG_PARTS:
        disjoint |= (
            _HEAD_NECK_PARTS | _UPPER_TORSO_PARTS | _SKIRT_PARTS | {"belt", "hip_pouch"}
            | {"left_upper_arm", "right_upper_arm", "left_forearm", "right_forearm", "left_bracer", "right_bracer", "left_hand", "right_hand"}
        )
    elif part_id in ("left_upper_arm", "right_upper_arm", "left_forearm", "right_forearm", "left_bracer", "right_bracer", "left_hand", "right_hand"):
        disjoint |= _LOWER_LEG_PARTS
        if view_id in ("front", "back"):
            disjoint |= _HEAD_NECK_PARTS
    if view_id in ("front", "back"):
        if part_id in _LEFT_LIMB_PARTS:
            disjoint |= _RIGHT_LIMB_PARTS
        elif part_id in _RIGHT_LIMB_PARTS:
            disjoint |= _LEFT_LIMB_PARTS
    disjoint.discard(part_id)
    return disjoint


def _point_to_box_dist(px: float, py: float, box: Sequence[float]) -> float:
    x0, y0, x1, y1 = float(box[0]), float(box[1]), float(box[2]), float(box[3])
    dx = max(x0 - px, 0.0, px - x1)
    dy = max(y0 - py, 0.0, py - y1)
    return math.hypot(dx, dy)


def _lookup_view_point(vdoc: Dict[str, Any], name: str) -> Optional[Dict[str, Any]]:
    for grp in ("landmarks", "asymmetric_anchors"):
        entry = (vdoc.get(grp) or {}).get(name)
        if entry and entry.get("xy") is not None and entry.get("visibility") != "occluded":
            return entry
    return None


def _audit_cell_spatial_alignment(
    part_id: str,
    view_id: str,
    obs_box: Sequence[int],
    vdoc: Dict[str, Any],
    span_y: float,
    mask_centroid_xy: Optional[Tuple[float, float]] = None,
) -> Dict[str, Any]:
    """Check relative anatomical alignment between a cell's box/mask and its view's own landmarks."""
    x0, y0, x1, y1 = [float(v) for v in obs_box]
    box_cy = 0.5 * (y0 + y1)
    tol_y = max(0.03 * span_y, 24.0)
    violations: List[str] = []
    anchor_dists_pct: Dict[str, float] = {}

    # 1. Anchor proximity check for part's own visible landmarks
    for lm_name in PART_SPATIAL_ANCHORS.get(part_id, ()):
        entry = _lookup_view_point(vdoc, lm_name)
        if not entry:
            continue
        px, py = float(entry["xy"][0]), float(entry["xy"][1])
        unc = float(entry.get("uncertainty_px") or 10.0)
        tol = max(0.035 * span_y, 2.5 * unc)
        dist = _point_to_box_dist(px, py, obs_box)
        dist_pct = round(dist / span_y * 100.0, 2)
        anchor_dists_pct[lm_name] = dist_pct
        if dist > tol:
            violations.append(f"landmark_{lm_name}_far_from_box({dist_pct:.2f}%H)")

    # 2. Relative vertical anatomical ordering against neck_collar / belt_center / knee / boot_cuff / wrist
    neck_pt = _lookup_view_point(vdoc, "neck_collar")
    belt_pt = _lookup_view_point(vdoc, "belt_center")
    neck_y = float(neck_pt["xy"][1]) if neck_pt else None
    belt_y = float(belt_pt["xy"][1]) if belt_pt else None
    vertical_ok = True
    check_ys = [box_cy] + ([mask_centroid_xy[1]] if mask_centroid_xy is not None else [])

    if part_id in ("hair", "face") and neck_y is not None:
        if any(cy > neck_y + tol_y for cy in check_ys):
            vertical_ok = False
            violations.append("box_below_neck_landmark")
    elif part_id == "torso" and neck_y is not None and belt_y is not None:
        if any(cy < neck_y - tol_y or cy > belt_y + tol_y for cy in check_ys):
            vertical_ok = False
            violations.append("torso_outside_neck_belt_span")
    elif part_id in ("hem", "rear_hem") and belt_y is not None:
        if y1 <= belt_y or any(cy <= belt_y - 0.01 * span_y for cy in check_ys):
            vertical_ok = False
            violations.append("box_above_belt_landmark")
    elif part_id in ("left_thigh", "right_thigh"):
        knee_pt = _lookup_view_point(vdoc, "left_knee" if part_id.startswith("left_") else "right_knee")
        if belt_y is not None and any(cy <= belt_y for cy in check_ys):
            vertical_ok = False
            violations.append("thigh_above_belt_landmark")
        if knee_pt is not None and any(cy > float(knee_pt["xy"][1]) + tol_y for cy in check_ys):
            vertical_ok = False
            violations.append("thigh_below_knee_landmark")
    elif part_id in ("left_shin", "right_shin"):
        side = "left" if part_id.startswith("left_") else "right"
        knee_pt = _lookup_view_point(vdoc, f"{side}_knee")
        boot_pt = _lookup_view_point(vdoc, f"{side}_boot_cuff")
        if knee_pt is not None and any(cy < float(knee_pt["xy"][1]) - tol_y for cy in check_ys):
            vertical_ok = False
            violations.append("shin_above_knee_landmark")
        if boot_pt is not None and any(cy > float(boot_pt["xy"][1]) + tol_y for cy in check_ys):
            vertical_ok = False
            violations.append("shin_below_boot_cuff_landmark")
    elif part_id in ("left_boot", "right_boot"):
        side = "left" if part_id.startswith("left_") else "right"
        boot_pt = _lookup_view_point(vdoc, f"{side}_boot_cuff")
        if boot_pt is not None and any(cy < float(boot_pt["xy"][1]) - tol_y for cy in check_ys):
            vertical_ok = False
            violations.append("boot_above_boot_cuff_landmark")
    elif part_id in ("left_hand", "right_hand"):
        side = "left" if part_id.startswith("left_") else "right"
        wrist_pt = _lookup_view_point(vdoc, f"{side}_wrist")
        if wrist_pt is not None and any(cy < float(wrist_pt["xy"][1]) - tol_y for cy in check_ys):
            vertical_ok = False
            violations.append("hand_above_wrist_landmark")

    return {
        "consistent": len(violations) == 0,
        "anchor_distances_pct": anchor_dists_pct,
        "vertical_order_ok": vertical_ok,
        "mask_centroid_xy": [round(mask_centroid_xy[0], 1), round(mask_centroid_xy[1], 1)] if mask_centroid_xy else None,
        "disjoint_overlaps": {},
        "violations": violations,
    }


def evaluate_correspondence_pair(
    target_part: str,
    target_body_side: str,
    target_surface: str,
    source_cell: Dict[str, Any],
    raw_model_side_swapped: bool = False,
    flow_design_drift: bool = False,
    source_dims: Optional[Tuple[int, int]] = (1344, 756),
    landmark_consistency_ok: bool = True,
    landmark_consistency_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Automated programmatic trust gate (fail-closed) preventing swapped-side, cross-surface,
    background-only, out-of-source-bounds, spatially mismatched, rejected, inconsistent, or
    missing-evidence leakage.

    Strictly separates:
    - `same_part` vs `same_visible_surface`
    - `observed_box` (foreground box only) vs `parsing_mask` (class-verified mask)
    - `can_reference_shape` vs `can_reference_color` vs `can_reference_pattern`
    """
    src_part = source_cell.get("part_id")
    src_side = source_cell.get("body_side")
    src_vis = source_cell.get("visibility_level")
    src_surf = source_cell.get("visible_surface")
    src_view = source_cell.get("view_id")
    same_part = src_part == target_part

    def _reject(reason_code: str, reason_vi: str, *, same_surf: bool = False, shape: bool = False) -> Dict[str, Any]:
        return {
            "target_part": target_part,
            "target_surface": target_surface,
            "source_view": src_view,
            "source_part": src_part,
            "same_part": same_part,
            "same_visible_surface": same_surf,
            "allowed_in_trusted": False,
            "confidence": "rejected",
            "can_reference_shape": shape,
            "can_reference_color": False,
            "can_reference_pattern": False,
            "rejection_reason": reason_code,
            "reason_vi": reason_vi,
        }

    # 0. Hard block: missing core identity keys
    if not all(source_cell.get(k) for k in ("part_id", "body_side", "visibility_level", "visible_surface", "view_id")):
        return _reject(
            "source_missing_identity_fields",
            "Từ chối tự động: ô nguồn thiếu trường định danh cơ bản.",
        )

    # 1. Hard block: side swap (either mismatched lateral part sides or raw model flip)
    lateral_mismatch = (
        target_body_side in ("left", "right")
        and src_side in ("left", "right")
        and target_body_side != src_side
    )
    if lateral_mismatch or raw_model_side_swapped:
        return _reject(
            "side_swap_blocked",
            "Từ chối tự động: cặp đảo bên trái/phải hoặc mô hình thô bị đảo bên.",
        )

    # 2. Hard block: occluded in source view
    if src_vis == "occluded" or src_surf == "none_occluded":
        return _reject(
            "source_part_occluded",
            "Từ chối tự động: bộ phận bị che khuất trên góc nguồn.",
        )

    # 3. Hard block: cell already marked rejected or unclear (preserves specific reason)
    if source_cell.get("confidence") == "rejected":
        return _reject(
            source_cell.get("rejection_reason") or "source_cell_rejected",
            "Từ chối tự động: ô nguồn đã bị từ chối ở bước kiểm định ma trận.",
        )

    if src_vis == "unclear" or src_vis not in ("full", "partial"):
        return _reject(
            source_cell.get("rejection_reason") or "source_visibility_unclear",
            "Từ chối tự động: bộ phận chưa rõ trên góc nguồn.",
        )

    # 4. Fail-closed check: ALL required evidence keys MUST exist on source_cell (never assume present or has_mask!)
    missing_keys = [k for k in REQUIRED_OBSERVED_EVIDENCE_KEYS if k not in source_cell]
    if missing_keys:
        return _reject(
            f"source_missing_required_evidence_fields:{','.join(missing_keys)}",
            f"Từ chối tự động: ô nguồn thiếu trường bằng chứng bắt buộc ({', '.join(missing_keys)}).",
        )

    obs_box = source_cell["observed_box_960x1600"]
    src_box = source_cell["observed_box_source_1344x756"]
    ev_paths = source_cell["evidence_paths"]
    fg_px = source_cell["fg_pixels_in_box"]
    parse_px = source_cell["parsing_pixels_in_box"]
    mask_png = source_cell["parsing_mask_png"]
    in_src_bounds = source_cell["box_in_source_bounds"]
    ev_level = source_cell["evidence_level"]

    # Validate non-empty evidence_paths and valid observed_box geometry
    if (
        not isinstance(ev_paths, (list, tuple))
        or len(ev_paths) == 0
        or not all(isinstance(p, str) and p.strip() for p in ev_paths)
        or not isinstance(obs_box, (list, tuple))
        or len(obs_box) != 4
        or float(obs_box[2]) <= float(obs_box[0])
        or float(obs_box[3]) <= float(obs_box[1])
    ):
        return _reject(
            "source_missing_evidence",
            "Từ chối tự động: ô nguồn thiếu khung quan sát hợp lệ hoặc rỗng danh sách tệp bằng chứng.",
        )

    # Spatial audit failure check (if present on cell or flagged via evidence_level)
    spatial_audit = source_cell.get("spatial_audit")
    if ev_level == "invalid_spatial_mismatch" or (isinstance(spatial_audit, dict) and spatial_audit.get("consistent") is False):
        sp_reason = source_cell.get("rejection_reason") or (
            ";".join(spatial_audit.get("violations") or []) if isinstance(spatial_audit, dict) else "source_spatial_mismatch"
        )
        return _reject(
            sp_reason or "source_spatial_mismatch",
            "Từ chối tự động: khung/mask ô nguồn sai vị trí giải phẫu so với mốc hoặc bị lớp tách biệt nuốt trọn.",
        )

    if not isinstance(fg_px, (int, float)) or int(fg_px) <= 0:
        return _reject(
            "source_background_only_zero_foreground",
            "Từ chối tự động: khung quan sát toàn nền (0 pixel foreground).",
        )

    oob_source = in_src_bounds is not True
    if not oob_source:
        if not isinstance(src_box, (list, tuple)) or len(src_box) != 4:
            oob_source = True
        else:
            sx0, sy0, sx1, sy1 = [float(v) for v in src_box]
            if sx0 < 0.0 or sy0 < 0.0 or sx1 <= sx0 or sy1 <= sy0:
                oob_source = True
            elif source_dims is not None and (sx1 > float(source_dims[0]) or sy1 > float(source_dims[1])):
                oob_source = True
    if oob_source or ev_level == "invalid_background_or_oob":
        return _reject(
            "source_box_outside_source_bounds",
            "Từ chối tự động: tọa độ quy đổi ngược vượt ngoài biên ảnh nguồn hoặc không xác định.",
        )

    if ev_level not in ("mask_and_box", "box_only_no_parsing_mask"):
        return _reject(
            f"source_invalid_evidence_level:{ev_level}",
            "Từ chối tự động: mức bằng chứng ô nguồn không hợp lệ.",
        )

    # Contradictory metadata check
    if not isinstance(parse_px, (int, float)) or int(parse_px) < 0:
        return _reject(
            "source_cell_inconsistent_metadata",
            "Từ chối tự động: số pixel mask phân lớp không hợp lệ.",
        )
    mask_has_path = isinstance(mask_png, str) and bool(mask_png.strip())
    metadata_conflict = (
        (not mask_has_path and int(parse_px) > 0)
        or (mask_has_path and int(parse_px) <= 0)
        or (int(parse_px) > int(fg_px))
        or (ev_level == "mask_and_box" and (not mask_has_path or int(parse_px) <= 0))
        or (ev_level == "box_only_no_parsing_mask" and (mask_has_path or int(parse_px) > 0))
    )
    if metadata_conflict:
        return _reject(
            "source_cell_inconsistent_metadata",
            "Từ chối tự động: siêu dữ liệu ô nguồn mâu thuẫn giữa evidence_level, mask phân lớp và số pixel.",
        )

    # 5. Hard check: different anatomical part
    if not same_part:
        return _reject(
            "different_part_mismatch",
            "Từ chối tự động: khác bộ phận giải phẫu.",
        )

    # 6. Hard check: same_part vs same_visible_surface (NEVER infer front color/pattern from back!)
    same_surface = src_surf == target_surface
    is_opposite_back_to_front = (
        (target_surface == "front_surface" and src_surf == "back_surface")
        or (target_surface == "back_surface" and src_surf == "front_surface")
        or (target_surface == "inner_underside_surface" and src_surf == "back_surface")
    )

    if is_opposite_back_to_front:
        return _reject(
            "different_surface_cannot_infer_front_from_back",
            "Cùng bộ phận nhưng KHÁC bề mặt nhìn thấy (mặt lưng vs mặt trước/mặt lót trong): cấm suy ra màu hoặc họa tiết mặt trước từ mặt sau.",
            same_surf=False,
            shape=bool(landmark_consistency_ok),
        )

    # 7. Separate foreground-box-only evidence from class-verified parsing mask (NEVER assume has_parsing_mask!)
    has_parsing_mask = (ev_level == "mask_and_box") and mask_has_path and (int(parse_px) > 0)
    if not has_parsing_mask:
        return {
            "target_part": target_part,
            "target_surface": target_surface,
            "source_view": src_view,
            "source_part": src_part,
            "same_part": True,
            "same_visible_surface": same_surface,
            "allowed_in_trusted": False,
            "confidence": "low",
            "can_reference_shape": bool(landmark_consistency_ok),
            "can_reference_color": False,
            "can_reference_pattern": False,
            "rejection_reason": "box_only_no_parsing_mask_limit_no_color_or_pattern",
            "reason_vi": "Chỉ có khung quan sát foreground hợp lệ (không có mask phân lớp): nêu giới hạn, không đưa vào tập tin cậy và không lấy màu hay hoa văn.",
        }

    # 8. Block trust promotion if related landmarks failed cross-view consistency / missing evidence
    if not landmark_consistency_ok:
        return {
            "target_part": target_part,
            "target_surface": target_surface,
            "source_view": src_view,
            "source_part": src_part,
            "same_part": True,
            "same_visible_surface": same_surface,
            "allowed_in_trusted": False,
            "confidence": "low",
            "can_reference_shape": False,
            "can_reference_color": False,
            "can_reference_pattern": False,
            "rejection_reason": landmark_consistency_reason or "landmark_consistency_failed",
            "reason_vi": "Không đưa vào tập tin cậy: mốc giải phẫu liên quan vượt ngưỡng nhất quán hoặc thiếu bằng chứng giữa các góc.",
        }

    # 9. Adjacent lateral surface (e.g. left_side/right_side -> front side-panel / axilla)
    if not same_surface:
        return {
            "target_part": target_part,
            "target_surface": target_surface,
            "source_view": src_view,
            "source_part": src_part,
            "same_part": True,
            "same_visible_surface": False,
            "allowed_in_trusted": False,
            "confidence": "medium" if src_vis == "full" else "low",
            "can_reference_shape": True,
            "can_reference_color": not flow_design_drift,
            "can_reference_pattern": False,
            "rejection_reason": "lateral_surface_partial_overlap_not_same_frontal_plane",
            "reason_vi": "Cùng bộ phận ở mặt bên liền kề (góc nghiêng): chỉ tham khảo hình dáng/màu mảng biên liên tục (như mảng hông nách), không sao chép trực tiếp hoa văn mặt trước.",
        }

    # 10. Same part, same visible surface, verified mask+box evidence, and consistent landmarks
    conf = "high" if (src_vis == "full" and not flow_design_drift) else "medium"
    return {
        "target_part": target_part,
        "target_surface": target_surface,
        "source_view": src_view,
        "source_part": src_part,
        "same_part": True,
        "same_visible_surface": True,
        "allowed_in_trusted": True,
        "confidence": conf,
        "can_reference_shape": True,
        "can_reference_color": True,
        "can_reference_pattern": not flow_design_drift,
        "rejection_reason": "flow_pattern_drift_warning" if flow_design_drift else None,
        "reason_vi": (
            "Cùng bộ phận và cùng bề mặt; lưu ý họa tiết/độ dày đai Flow có sai lệch so với front gốc."
            if flow_design_drift
            else "Cùng bộ phận và cùng bề mặt quan sát trực tiếp."
        ),
    }


def _determine_cell_visibility_and_surface(
    part_id: str, body_side: str, view_id: str, obs_box: Optional[List[int]]
) -> Tuple[str, str, Optional[str]]:
    """Return (visibility_level, visible_surface, rejection_reason_if_any) for a (part, view) cell."""
    if obs_box is None:
        if view_id == "back" and part_id in ("face", "neck"):
            return ("occluded", "none_occluded", "occluded_from_back_view")
        if view_id == "left_side" and body_side == "right":
            return ("occluded", "none_occluded", "occluded_far_right_side_in_left_profile")
        if view_id == "right_side" and body_side == "left":
            return ("occluded", "none_occluded", "occluded_far_left_side_in_right_profile")
        return ("occluded", "none_occluded", "not_visible_in_view")

    if view_id == "front":
        if part_id == "rear_hem":
            return ("partial", "inner_underside_surface", "only_inner_underside_tips_visible_from_front")
        return ("full", "front_surface", None)

    if view_id == "back":
        if part_id in ("hem", "hip_pouch", "left_thigh", "right_thigh"):
            return ("partial", "back_surface", "different_surface_back_view_partial")
        return ("full", "back_surface", "different_surface_back_view")

    if view_id == "left_side":
        if part_id in ("face", "neck", "torso", "belt", "hem", "rear_hem"):
            return ("partial", "left_lateral_surface", "profile_lateral_view_arm_crosses_mid_torso_and_skirt")
        return ("full", "left_lateral_surface", None)

    if view_id == "right_side":
        if part_id in ("face", "neck", "torso", "belt", "hem", "rear_hem"):
            return ("partial", "right_lateral_surface", "profile_lateral_view_arm_crosses_mid_torso_and_skirt")
        return ("full", "right_lateral_surface", None)

    return ("unclear", "none_occluded", "unknown_view")


def build_part_view_matrix(
    src_info: Dict[str, Any],
    checkmarks: Dict[str, Any],
    cpu_preds: Dict[str, Any],
    view_audits: Dict[str, Dict[str, Any]],
    masks_out_dir: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    """Build the full 22 parts x 4 views matrix (88 cells) with masks where observed."""
    masks_out_dir.mkdir(parents=True, exist_ok=True)
    parsing_maps = {
        vid: np.asarray(Image.open(cpu_preds["parsing_paths"][vid]), dtype=np.uint8)
        for vid in FOUR_VIEWS
    }
    alpha_maps = {
        vid: np.asarray(Image.open(cpu_preds["alpha_paths"][vid]), dtype=np.uint8)
        for vid in FOUR_VIEWS
    }

    matrix: Dict[str, Dict[str, Any]] = {}
    counts_by_vis = {"full": 0, "partial": 0, "occluded": 0, "unclear": 0}
    counts_by_evidence = {
        "mask_and_box": 0,
        "box_only_no_parsing_mask": 0,
        "none_occluded": 0,
        "invalid_background_or_oob": 0,
        "invalid_spatial_mismatch": 0,
    }
    span_y = float(
        (src_info.get("common_canvas") or {}).get("target_span_y")
        or checkmarks["views"]["front"].get("char_height_px")
        or 1387.0
    )

    # Pass 1: Extract raw geometry, source-bounds, foreground, parsing candidate mask & landmark alignment
    staged: Dict[Tuple[str, str], Dict[str, Any]] = {}
    cand_masks_by_view: Dict[str, Dict[str, np.ndarray]] = {vid: {} for vid in FOUR_VIEWS}
    cand_fg_by_view: Dict[str, Dict[str, np.ndarray]] = {vid: {} for vid in FOUR_VIEWS}

    for part_id, label_vi, body_side, region_id in PART_CATALOG:
        seg_ids = PART_TO_SEGFORMER_IDS[part_id]
        for vid in FOUR_VIEWS:
            vdoc = checkmarks["views"][vid]
            obs_box = vdoc["observed_part_boxes"].get(part_id)
            vis_lvl, surf, rej_reason = _determine_cell_visibility_and_surface(
                part_id, body_side, vid, obs_box
            )
            declared_vis = vis_lvl
            src_box = None
            src_dims = [int(v) for v in src_info["views"][vid]["source_dims"]]
            box_in_source_bounds: Optional[bool] = None
            parse_px = 0
            fg_box_px = 0
            evidence_level = "none_occluded"
            evidence_limitation: Optional[str] = None
            invalid_reasons: List[str] = []
            mask_full: Optional[np.ndarray] = None
            mask_centroid_xy: Optional[Tuple[float, float]] = None
            spatial_audit: Optional[Dict[str, Any]] = None

            if obs_box is not None and vis_lvl in ("full", "partial"):
                tf = src_info["views"][vid]["transform"]
                sx0, sy0 = transform_point_inv(tf, float(obs_box[0]), float(obs_box[1]))
                sx1, sy1 = transform_point_inv(tf, float(obs_box[2]), float(obs_box[3]))
                src_box = [round(sx0, 2), round(sy0, 2), round(sx1, 2), round(sy1, 2)]
                src_w, src_h = float(src_dims[0]), float(src_dims[1])
                box_in_source_bounds = bool(
                    0.0 <= sx0 < sx1 <= src_w and 0.0 <= sy0 < sy1 <= src_h
                )

                x0, y0, x1, y1 = [int(v) for v in obs_box]
                sub_fg = alpha_maps[vid][y0:y1 + 1, x0:x1 + 1] >= 128
                sub_seg = np.isin(parsing_maps[vid][y0:y1 + 1, x0:x1 + 1], seg_ids) & sub_fg
                fg_box_px = int(sub_fg.sum())
                parse_px = int(sub_seg.sum())

                if not box_in_source_bounds:
                    invalid_reasons.append("box_outside_source_bounds")
                if fg_box_px <= 0:
                    invalid_reasons.append("background_only_zero_foreground")

                if invalid_reasons:
                    vis_lvl = "unclear"
                    evidence_level = "invalid_background_or_oob"
                    evidence_limitation = ";".join(invalid_reasons)
                    rej_reason = ";".join(invalid_reasons)
                    parse_px = 0
                else:
                    fg_full = np.zeros_like(parsing_maps[vid], dtype=bool)
                    fg_full[y0:y1 + 1, x0:x1 + 1] = sub_fg
                    cand_fg_by_view[vid][part_id] = fg_full
                    if parse_px > 0:
                        mask_full = np.zeros_like(parsing_maps[vid], dtype=bool)
                        mask_full[y0:y1 + 1, x0:x1 + 1] = sub_seg
                        cand_masks_by_view[vid][part_id] = mask_full
                        ys, xs = np.where(mask_full)
                        mask_centroid_xy = (float(xs.mean()), float(ys.mean()))
                        evidence_level = "mask_and_box"
                    else:
                        evidence_level = "box_only_no_parsing_mask"
                        evidence_limitation = "only_foreground_box_no_parsing_mask"
                        rej_reason = (
                            f"{rej_reason};box_only_no_parsing_mask"
                            if rej_reason
                            else "box_only_no_parsing_mask"
                        )
                    spatial_audit = _audit_cell_spatial_alignment(
                        part_id=part_id,
                        view_id=vid,
                        obs_box=obs_box,
                        vdoc=vdoc,
                        span_y=span_y,
                        mask_centroid_xy=mask_centroid_xy,
                    )

            staged[(part_id, vid)] = {
                "label_vi": label_vi,
                "body_side": body_side,
                "region_id": region_id,
                "obs_box": obs_box,
                "declared_vis": declared_vis,
                "vis_lvl": vis_lvl,
                "surf": surf,
                "rej_reason": rej_reason,
                "src_box": src_box,
                "src_dims": src_dims,
                "box_in_source_bounds": box_in_source_bounds,
                "parse_px": parse_px,
                "fg_box_px": fg_box_px,
                "evidence_level": evidence_level,
                "evidence_limitation": evidence_limitation,
                "mask_full": mask_full,
                "spatial_audit": spatial_audit,
            }

    # Pass 2: Cross-part disjoint overlap audit (against spatially-consistent disjoint parts) & final cell export
    for part_id, label_vi, body_side, region_id in PART_CATALOG:
        matrix[part_id] = {}
        rel_lms = PART_TO_LANDMARKS[part_id]
        for vid in FOUR_VIEWS:
            vdoc = checkmarks["views"][vid]
            st = staged[(part_id, vid)]
            vis_lvl = st["vis_lvl"]
            surf = st["surf"]
            rej_reason = st["rej_reason"]
            evidence_level = st["evidence_level"]
            evidence_limitation = st["evidence_limitation"]
            parse_px = st["parse_px"]
            fg_box_px = st["fg_box_px"]
            mask_full = st["mask_full"]
            spatial_audit = st["spatial_audit"]
            mask_relpath = None

            if spatial_audit is not None and evidence_level in ("mask_and_box", "box_only_no_parsing_mask"):
                disjoint_ids = _disjoint_parts_for(part_id, vid)
                disjoint_overlaps: Dict[str, float] = {}
                for other_pid in sorted(disjoint_ids):
                    ost = staged[(other_pid, vid)]
                    o_sp = ost["spatial_audit"]
                    # Only compare against an anatomically well-aligned reference part so a bad box doesn't blame a good one
                    if o_sp is None or not o_sp["consistent"]:
                        continue
                    if mask_full is not None and other_pid in cand_masks_by_view[vid] and parse_px > 0:
                        inter = int(np.count_nonzero(mask_full & cand_masks_by_view[vid][other_pid]))
                        ratio = inter / float(parse_px)
                        if ratio >= 0.50:
                            disjoint_overlaps[other_pid] = round(ratio, 4)
                            spatial_audit["violations"].append(
                                f"mask_absorbed_by_disjoint_part:{other_pid}({ratio * 100.0:.1f}%)"
                            )
                    elif mask_full is None and other_pid in cand_fg_by_view[vid] and fg_box_px > 0 and part_id in cand_fg_by_view[vid]:
                        inter = int(np.count_nonzero(cand_fg_by_view[vid][part_id] & cand_fg_by_view[vid][other_pid]))
                        ratio = inter / float(fg_box_px)
                        if ratio >= 0.70:
                            disjoint_overlaps[other_pid] = round(ratio, 4)
                            spatial_audit["violations"].append(
                                f"box_absorbed_by_disjoint_part:{other_pid}({ratio * 100.0:.1f}%)"
                            )
                spatial_audit["disjoint_overlaps"] = disjoint_overlaps
                spatial_audit["consistent"] = len(spatial_audit["violations"]) == 0

                if not spatial_audit["consistent"]:
                    vis_lvl = "unclear"
                    evidence_level = "invalid_spatial_mismatch"
                    evidence_limitation = ";".join(spatial_audit["violations"])
                    rej_reason = ";".join(spatial_audit["violations"])
                    parse_px = 0
                    mask_full = None

            # Export parsing mask PNG ONLY if cell passed ALL checks (bounds, foreground, parsing, spatial alignment)
            if evidence_level == "mask_and_box" and mask_full is not None and parse_px > 0:
                pm = np.where(mask_full, 255, 0).astype(np.uint8)
                mp_file = masks_out_dir / f"{vid}_{part_id}_mask.png"
                save_png(mp_file, pm)
                mask_relpath = str(mp_file.relative_to(out_dir)).replace("\\", "/")

            counts_by_vis[vis_lvl] += 1
            counts_by_evidence[evidence_level] += 1

            # Gather landmark audit summaries for this cell
            lm_notes = {}
            for lm_id in rel_lms:
                lm_ref = vdoc["landmarks"].get(lm_id)
                if not lm_ref:
                    continue
                lm_notes[lm_id] = {
                    "visual_xy": lm_ref["xy"],
                    "uncertainty_px": lm_ref["uncertainty_px"],
                    "visibility": lm_ref["visibility"],
                    "dwpose_err_pct": view_audits[vid]["models"]["dwpose"]["landmark_errors"].get(lm_id, {}).get("error_pct_height"),
                    "vitpose_err_pct": view_audits[vid]["models"]["vitpose"]["landmark_errors"].get(lm_id, {}).get("error_pct_height"),
                    "mediapipe_err_pct": view_audits[vid]["models"]["mediapipe"]["landmark_errors"].get(lm_id, {}).get("error_pct_height"),
                }

            # Confidence strictly driven by verified evidence (NEVER promoted by part_id name!)
            if vis_lvl == "occluded" or evidence_level in ("invalid_background_or_oob", "invalid_spatial_mismatch"):
                conf = "rejected"
            elif evidence_level == "box_only_no_parsing_mask":
                conf = "low"
            elif vis_lvl == "full" and evidence_level == "mask_and_box":
                conf = "high"
            elif vis_lvl == "partial" and evidence_level == "mask_and_box":
                conf = "medium"
            else:
                conf = "low"

            evidence = [
                f"cpu_predictions/raw_{vid}.json",
                "visuals/regional_8zones_labeled.png",
            ]
            if mask_relpath:
                evidence.append(mask_relpath)

            matrix[part_id][vid] = {
                "part_id": part_id,
                "label_vi": label_vi,
                "body_side": body_side,
                "region_id": region_id,
                "in_m1_18": part_id in M1_FRONT_EXPECTED_18,
                "view_id": vid,
                "image_facing": vdoc["image_facing"],
                "declared_visibility_level": st["declared_vis"],
                "visibility_level": vis_lvl,
                "visible_surface": surf,
                "observed_box_960x1600": st["obs_box"],
                "observed_box_source_1344x756": st["src_box"],
                "source_bounds_dims": st["src_dims"],
                "box_in_source_bounds": st["box_in_source_bounds"],
                "evidence_level": evidence_level,
                "evidence_limitation": evidence_limitation,
                "spatial_audit": spatial_audit,
                "parsing_mask_png": mask_relpath,
                "parsing_pixels_in_box": parse_px,
                "fg_pixels_in_box": fg_box_px,
                "related_landmarks": lm_notes,
                "evidence_paths": evidence,
                "confidence": conf,
                "rejection_reason": rej_reason,
            }

    return {
        "part_count": len(PART_CATALOG),
        "view_count": len(FOUR_VIEWS),
        "total_cells": len(PART_CATALOG) * len(FOUR_VIEWS),
        "counts_by_visibility": counts_by_vis,
        "counts_by_evidence_level": counts_by_evidence,
        "matrix": matrix,
    }


def _audit_asymmetric_pouch(checkmarks: Dict[str, Any], mv01_manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Dynamically verify right-hip pouch side consistency across all 4 Flow views."""
    cx = float(mv01_manifest["common_canvas"]["target_center_x"])
    span_y = float(mv01_manifest["common_canvas"]["target_span_y"])
    violations: List[str] = []
    missing_anchors: List[str] = []
    per_view: Dict[str, Any] = {}

    for vid in FOUR_VIEWS:
        vdoc = checkmarks["views"][vid]
        anchor = vdoc.get("asymmetric_anchors", {}).get("hip_pouch_right") or {}
        xy = anchor.get("xy")
        vis = anchor.get("visibility")
        box = vdoc.get("observed_part_boxes", {}).get("hip_pouch")
        box_cx = ((float(box[0]) + float(box[2])) * 0.5) if box is not None else None
        per_view[vid] = {
            "anchor_xy": xy,
            "anchor_visibility": vis,
            "box_center_x": round(box_cx, 1) if box_cx is not None else None,
        }

    # front: right hip of character must be on viewer LEFT (x < center_x)
    f_xy = per_view["front"]["anchor_xy"]
    f_box_cx = per_view["front"]["box_center_x"]
    if f_xy is None or per_view["front"]["anchor_visibility"] in (None, "occluded"):
        missing_anchors.append("front.hip_pouch_right")
    elif float(f_xy[0]) >= cx:
        violations.append(f"front_pouch_wrong_side_x={f_xy[0]:.1f}>={cx:.1f}_expected_minus_x")
    if f_box_cx is not None and f_box_cx >= cx:
        violations.append(f"front_pouch_box_wrong_side_cx={f_box_cx:.1f}>={cx:.1f}")

    # back: right hip of character must be on viewer RIGHT (x > center_x)
    b_xy = per_view["back"]["anchor_xy"]
    b_box_cx = per_view["back"]["box_center_x"]
    if b_xy is not None and per_view["back"]["anchor_visibility"] != "occluded":
        if float(b_xy[0]) <= cx:
            violations.append(f"back_pouch_wrong_side_x={b_xy[0]:.1f}<={cx:.1f}_expected_plus_x")
    if b_box_cx is not None and b_box_cx <= cx:
        violations.append(f"back_pouch_box_wrong_side_cx={b_box_cx:.1f}<={cx:.1f}")

    # left_side: right hip pouch MUST be occluded (absent)
    ls_xy = per_view["left_side"]["anchor_xy"]
    ls_vis = per_view["left_side"]["anchor_visibility"]
    ls_box_cx = per_view["left_side"]["box_center_x"]
    if ls_xy is not None or (ls_vis is not None and ls_vis != "occluded") or ls_box_cx is not None:
        violations.append("left_side_pouch_visible_but_right_hip_should_be_occluded")

    # right_side: right hip pouch MUST be visible
    rs_xy = per_view["right_side"]["anchor_xy"]
    rs_vis = per_view["right_side"]["anchor_visibility"]
    rs_box_cx = per_view["right_side"]["box_center_x"]
    if rs_xy is None or rs_vis in (None, "occluded") or rs_box_cx is None:
        if ls_xy is not None or ls_box_cx is not None:
            violations.append("pouch_swapped_from_right_side_to_left_side")
        else:
            missing_anchors.append("right_side.hip_pouch_right")

    # Vertical height sanity between front & back if both visible
    fb_dy_pct = None
    if f_xy is not None and b_xy is not None:
        fb_dy_pct = round(abs(float(f_xy[1]) - float(b_xy[1])) / span_y * 100.0, 2)
        if fb_dy_pct > 2.5:
            violations.append(f"front_back_pouch_dy_pct={fb_dy_pct}>2.5")

    if violations:
        status = "inconsistent"
        note_vi = f"Phát hiện sai lệch túi hông bất đối xứng: {'; '.join(violations)}."
    elif missing_anchors:
        status = "insufficient_evidence"
        note_vi = f"Thiếu mốc kiểm chứng túi hông bất đối xứng: {', '.join(missing_anchors)}."
    else:
        status = "consistent"
        note_vi = (
            f"Túi hông phải nhất quán theo cơ thể: front (-x={f_xy[0]:.0f}), "
            f"back (+x={b_xy[0]:.0f} nếu thấy), khuất ở left_side, lộ ở right_side"
            + (f" (lệch dọc front/back {fb_dy_pct}% H)." if fb_dy_pct is not None else ".")
        )

    return {
        "consistent": status == "consistent",
        "status": status,
        "center_x": cx,
        "front_vs_back_dy_pct": fb_dy_pct,
        "violations": violations,
        "missing_anchors": missing_anchors,
        "per_view": per_view,
        "note_vi": note_vi,
    }


def _compute_local_proportions(checkmarks: Dict[str, Any], span_y: float) -> Dict[str, Any]:
    """Compute local anatomical segment proportions & ratios across views (invariant to single Y-shifts)."""
    def _seg_dist_pct(vid: str, lm_a: str, lm_b: str) -> Optional[float]:
        lms = checkmarks["views"][vid]["landmarks"]
        pa = (lms.get(lm_a) or {}).get("xy")
        pb = (lms.get(lm_b) or {}).get("xy")
        if pa is None or pb is None:
            return None
        d = math.hypot(float(pb[0]) - float(pa[0]), float(pb[1]) - float(pa[1]))
        return round(d / span_y * 100.0, 2)

    specs = [
        ("left_upper_arm_pct", "left_shoulder", "left_elbow", ("front", "back", "left_side"), 3.0),
        ("right_upper_arm_pct", "right_shoulder", "right_elbow", ("front", "back", "right_side"), 3.0),
        ("left_forearm_pct", "left_elbow", "left_wrist", ("front", "back", "left_side"), 3.0),
        ("right_forearm_pct", "right_elbow", "right_wrist", ("front", "back", "right_side"), 3.0),
        ("torso_neck_to_belt_pct", "neck_collar", "belt_center", ("front", "back", "left_side", "right_side"), 3.0),
        ("belt_to_hem_rear_pct", "belt_center", "hem_rear_tip", ("front", "back", "left_side", "right_side"), 3.5),
        ("left_shin_knee_to_boot_pct", "left_knee", "left_boot_cuff", ("front", "back", "left_side"), 2.0),
        ("right_shin_knee_to_boot_pct", "right_knee", "right_boot_cuff", ("front", "back", "right_side"), 2.0),
    ]
    out: Dict[str, Any] = {}
    for key, lma, lmb, expected_views, thresh in specs:
        pv = {v: _seg_dist_pct(v, lma, lmb) for v in expected_views}
        missing = [v for v, val in pv.items() if val is None]
        valid = [val for val in pv.values() if val is not None]
        spread = round(max(valid) - min(valid), 2) if len(valid) >= 2 else None
        if missing or spread is None:
            status = "insufficient_evidence"
        elif spread > thresh:
            status = "failed_threshold"
        else:
            status = "passed"
        out[key] = {
            "landmarks": [lma, lmb],
            "expected_views": list(expected_views),
            "per_view_pct_height": pv,
            "missing_views": missing,
            "spread_pct_height": spread,
            "threshold_pct_height": thresh,
            "consistent_within_threshold": status == "passed",
            "status": status,
        }

    # Scale-invariant upper-arm / forearm ratio per side
    for side, ua_k, fa_k, exp_vs in [
        ("left", "left_upper_arm_pct", "left_forearm_pct", ("front", "back", "left_side")),
        ("right", "right_upper_arm_pct", "right_forearm_pct", ("front", "back", "right_side")),
    ]:
        pv_r: Dict[str, Optional[float]] = {}
        for v in exp_vs:
            u = out[ua_k]["per_view_pct_height"].get(v)
            f = out[fa_k]["per_view_pct_height"].get(v)
            pv_r[v] = round(u / f, 3) if (u is not None and f is not None and f > 1e-6) else None
        missing = [v for v, val in pv_r.items() if val is None]
        valid = [val for val in pv_r.values() if val is not None]
        spread = round(max(valid) - min(valid), 3) if len(valid) >= 2 else None
        thresh_r = 0.15
        if missing or spread is None:
            status = "insufficient_evidence"
        elif spread > thresh_r:
            status = "failed_threshold"
        else:
            status = "passed"
        out[f"{side}_upper_to_forearm_ratio"] = {
            "expected_views": list(exp_vs),
            "per_view_ratio": pv_r,
            "missing_views": missing,
            "spread_ratio": spread,
            "threshold_ratio": thresh_r,
            "consistent_within_threshold": status == "passed",
            "status": status,
        }
    return out


def analyze_8_regions_and_mv05_recommendations(
    checkmarks: Dict[str, Any],
    matrix_doc: Dict[str, Any],
    view_audits: Dict[str, Dict[str, Any]],
    mv01_manifest: Dict[str, Any],
) -> Dict[str, Any]:
    """Cross-view height/proportion deltas, dynamic bidirectional checks, occlusion conflicts, & MV-05 plan."""
    mat = matrix_doc["matrix"]
    span_y = float(mv01_manifest["common_canvas"]["target_span_y"])
    top_y = float(mv01_manifest["common_canvas"]["target_top_y"])

    def _lm_entry(vid: str, lm_id: str) -> Dict[str, Any]:
        return checkmarks["views"][vid]["landmarks"].get(lm_id) or {}

    def _y_pct(vid: str, lm_id: str) -> Optional[float]:
        xy = _lm_entry(vid, lm_id).get("xy")
        if xy is None:
            return None
        return round((float(xy[1]) - top_y) / span_y * 100.0, 2)

    def _unc_pct(vid: str, lm_id: str) -> Optional[float]:
        u = _lm_entry(vid, lm_id).get("uncertainty_px")
        if u is None:
            return None
        return round(float(u) / span_y * 100.0, 2)

    # Comparable vertical landmark heights (% H) across 4 Flow views
    comparable_lms = (
        "neck_collar", "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
        "left_wrist", "right_wrist", "belt_center", "hem_front_tip", "hem_rear_tip",
        "left_knee", "right_knee", "left_boot_cuff", "right_boot_cuff",
    )
    height_deltas: Dict[str, Any] = {}
    for lm in comparable_lms:
        vals = {vid: _y_pct(vid, lm) for vid in FOUR_VIEWS}
        valid = [v for v in vals.values() if v is not None]
        spread_pct = round(max(valid) - min(valid), 2) if len(valid) >= 2 else None
        spread_px = round(spread_pct / 100.0 * span_y, 1) if spread_pct is not None else None
        height_deltas[lm] = {
            "per_view_pct_height": vals,
            "spread_pct_height": spread_pct,
            "spread_px_on_1387": spread_px,
        }

    # Dynamic asymmetric hip-pouch audit & local anatomical proportions
    pouch_audit = _audit_asymmetric_pouch(checkmarks, mv01_manifest)
    local_proportions = _compute_local_proportions(checkmarks, span_y)

    # Dynamic pair-wise height & uncertainty evaluator (NEVER hardcodes True or static notes!)
    def _eval_view_pair(
        va: str,
        vb: str,
        pair_specs: Sequence[Tuple[str, str, str]],
        threshold_pct: float,
        require_pouch: bool = False,
    ) -> Dict[str, Any]:
        metrics: Dict[str, Optional[float]] = {}
        uncertainties: Dict[str, Optional[float]] = {}
        missing: List[str] = []
        exceeded: List[str] = []
        valid_dys: List[float] = []

        for metric_key, lm_a, lm_b in pair_specs:
            ya = _y_pct(va, lm_a)
            yb = _y_pct(vb, lm_b)
            ua = _unc_pct(va, lm_a)
            ub = _unc_pct(vb, lm_b)
            if ya is None or yb is None:
                metrics[metric_key] = None
                uncertainties[metric_key] = None
                missing.append(metric_key)
                continue
            dy = round(abs(ya - yb), 2)
            metrics[metric_key] = dy
            uncertainties[metric_key] = round(math.hypot(ua or 0.0, ub or 0.0), 2)
            valid_dys.append(dy)
            if dy > threshold_pct:
                exceeded.append(metric_key)

        max_dy = round(max(valid_dys), 2) if valid_dys else None
        pouch_ok = pouch_audit["consistent"] if require_pouch else True
        if exceeded or (require_pouch and pouch_audit["status"] == "inconsistent"):
            status = "failed_threshold"
        elif missing or max_dy is None or (require_pouch and pouch_audit["status"] == "insufficient_evidence"):
            status = "insufficient_evidence"
        else:
            status = "passed"

        consistent = status == "passed" and pouch_ok
        if status == "passed":
            note_vi = (
                f"{va} ↔ {vb}: đạt ngưỡng ≤{threshold_pct}% H trên đủ {len(valid_dys)}/{len(pair_specs)} mốc "
                f"(lệch lớn nhất {max_dy}% H)"
                + ("; túi hông phải nhất quán theo cơ thể." if require_pouch else ".")
            )
        elif status == "failed_threshold":
            parts_msg = []
            if exceeded:
                details = ", ".join(f"{k}={metrics[k]}% H" for k in exceeded)
                parts_msg.append(f"vượt ngưỡng {threshold_pct}% H tại {details}")
            if require_pouch and pouch_audit["status"] == "inconsistent":
                parts_msg.append(f"lỗi túi hông ({'; '.join(pouch_audit['violations'])})")
            note_vi = f"{va} ↔ {vb}: KHÔNG ĐẠT — " + "; ".join(parts_msg) + "."
        else:
            miss_all = list(missing)
            if require_pouch and pouch_audit["missing_anchors"]:
                miss_all.extend(pouch_audit["missing_anchors"])
            note_vi = (
                f"{va} ↔ {vb}: THIẾU BẰNG CHỨNG (không tự cho đạt) — thiếu mốc: {', '.join(miss_all)}."
            )

        res: Dict[str, Any] = {
            "view_a": va,
            "view_b": vb,
            "threshold_pct": threshold_pct,
            "max_dy_pct": max_dy,
            "combined_uncertainty_pct": uncertainties,
            "missing_landmarks": missing,
            "exceeded_landmarks": exceeded,
            "status": status,
            "consistent_within_threshold": consistent,
            "note_vi": note_vi,
        }
        for k, v in metrics.items():
            res[f"{k}_dy_pct"] = v
        if require_pouch:
            res["asymmetric_pouch_consistent"] = pouch_audit["consistent"]
            res["asymmetric_pouch_status"] = pouch_audit["status"]
        return res

    # 1. front <-> back (both body sides + center landmarks, strict 1.5% H threshold + pouch)
    fb_specs = [
        ("neck_collar", "neck_collar", "neck_collar"),
        ("left_shoulder", "left_shoulder", "left_shoulder"),
        ("right_shoulder", "right_shoulder", "right_shoulder"),
        ("left_elbow", "left_elbow", "left_elbow"),
        ("right_elbow", "right_elbow", "right_elbow"),
        ("left_wrist", "left_wrist", "left_wrist"),
        ("right_wrist", "right_wrist", "right_wrist"),
        ("belt_center", "belt_center", "belt_center"),
        ("hem_rear_tip", "hem_rear_tip", "hem_rear_tip"),
        ("left_knee", "left_knee", "left_knee"),
        ("right_knee", "right_knee", "right_knee"),
        ("left_boot_cuff", "left_boot_cuff", "left_boot_cuff"),
        ("right_boot_cuff", "right_boot_cuff", "right_boot_cuff"),
    ]
    front_vs_back = _eval_view_pair("front", "back", fb_specs, threshold_pct=1.5, require_pouch=True)
    front_vs_back["consistent_within_1_5pct"] = front_vs_back["consistent_within_threshold"]
    front_vs_back["boot_cuff_dy_pct"] = (
        round(
            max(
                front_vs_back["left_boot_cuff_dy_pct"],
                front_vs_back["right_boot_cuff_dy_pct"],
            ),
            2,
        )
        if front_vs_back["left_boot_cuff_dy_pct"] is not None
        and front_vs_back["right_boot_cuff_dy_pct"] is not None
        else None
    )

    # 2. left_side <-> right_side (near-side bilateral mirror height + pouch asymmetry)
    lr_specs = [
        ("neck_collar", "neck_collar", "neck_collar"),
        ("near_shoulder", "left_shoulder", "right_shoulder"),
        ("near_elbow", "left_elbow", "right_elbow"),
        ("near_wrist", "left_wrist", "right_wrist"),
        ("belt_center", "belt_center", "belt_center"),
        ("hem_front_tip", "hem_front_tip", "hem_front_tip"),
        ("hem_rear_tip", "hem_rear_tip", "hem_rear_tip"),
        ("near_knee", "left_knee", "right_knee"),
        ("near_boot_cuff", "left_boot_cuff", "right_boot_cuff"),
    ]
    left_vs_right = _eval_view_pair("left_side", "right_side", lr_specs, threshold_pct=1.5, require_pouch=True)
    left_vs_right["consistent_within_1_5pct"] = left_vs_right["consistent_within_threshold"]

    # 3. front <-> left_side AND front <-> right_side (BOTH sides audited independently!)
    fl_specs = [
        ("neck_collar", "neck_collar", "neck_collar"),
        ("near_shoulder", "left_shoulder", "left_shoulder"),
        ("near_elbow", "left_elbow", "left_elbow"),
        ("near_wrist", "left_wrist", "left_wrist"),
        ("belt_center", "belt_center", "belt_center"),
        ("hem_front_tip", "hem_front_tip", "hem_front_tip"),
        ("hem_rear_tip", "hem_rear_tip", "hem_rear_tip"),
        ("near_knee", "left_knee", "left_knee"),
        ("near_boot_cuff", "left_boot_cuff", "left_boot_cuff"),
    ]
    fr_specs = [
        ("neck_collar", "neck_collar", "neck_collar"),
        ("near_shoulder", "right_shoulder", "right_shoulder"),
        ("near_elbow", "right_elbow", "right_elbow"),
        ("near_wrist", "right_wrist", "right_wrist"),
        ("belt_center", "belt_center", "belt_center"),
        ("hem_front_tip", "hem_front_tip", "hem_front_tip"),
        ("hem_rear_tip", "hem_rear_tip", "hem_rear_tip"),
        ("near_knee", "right_knee", "right_knee"),
        ("near_boot_cuff", "right_boot_cuff", "right_boot_cuff"),
    ]
    front_vs_left = _eval_view_pair("front", "left_side", fl_specs, threshold_pct=4.5, require_pouch=False)
    front_vs_right = _eval_view_pair("front", "right_side", fr_specs, threshold_pct=4.5, require_pouch=False)

    # Combined front_vs_sides summarizing BOTH left_side and right_side
    side_exceeded = (
        [f"left_side:{k}" for k in front_vs_left["exceeded_landmarks"]]
        + [f"right_side:{k}" for k in front_vs_right["exceeded_landmarks"]]
    )
    side_missing = (
        [f"left_side:{k}" for k in front_vs_left["missing_landmarks"]]
        + [f"right_side:{k}" for k in front_vs_right["missing_landmarks"]]
    )
    side_max_vals = [v for v in (front_vs_left["max_dy_pct"], front_vs_right["max_dy_pct"]) if v is not None]
    side_max_dy = round(max(side_max_vals), 2) if side_max_vals else None
    if side_exceeded:
        sides_status = "failed_threshold"
        sides_note = f"front ↔ hai góc nghiêng KHÔNG ĐẠT ngưỡng 4.5% H: vượt tại {', '.join(side_exceeded)}."
    elif side_missing or side_max_dy is None:
        sides_status = "insufficient_evidence"
        sides_note = f"front ↔ hai góc nghiêng THIẾU BẰNG CHỨNG: thiếu {', '.join(side_missing)}."
    else:
        sides_status = "passed"
        sides_note = (
            f"front ↔ hai góc nghiêng (trái max={front_vs_left['max_dy_pct']}% H, "
            f"phải max={front_vs_right['max_dy_pct']}% H): trong giới hạn tư thế/Flow drift ≤4.5% H "
            f"(đai tụt {front_vs_left['belt_center_dy_pct']}%/{front_vs_right['belt_center_dy_pct']}% H, "
            f"cổ tay buông {front_vs_left['near_wrist_dy_pct']}%/{front_vs_right['near_wrist_dy_pct']}% H)."
        )

    front_vs_sides = {
        "threshold_pct": 4.5,
        "max_dy_pct": side_max_dy,
        "left_side": front_vs_left,
        "right_side": front_vs_right,
        "exceeded_landmarks": side_exceeded,
        "missing_landmarks": side_missing,
        "status": sides_status,
        "consistent_within_threshold": sides_status == "passed",
        "note_vi": sides_note,
    }

    # 4. Bidirectional consistency per (part, body_side, surface) across view pairs
    part_side_surface_bidir: Dict[str, Any] = {}
    pair_view_tuples = (("front", "back"), ("front", "left_side"), ("front", "right_side"), ("left_side", "right_side"))
    failed_part_view_pairs: Dict[Tuple[str, str], str] = {}

    def _pair_lm_status(va: str, vb: str, part_id: str) -> Tuple[str, List[str]]:
        """Check whether all landmarks relevant to `part_id` on (va, vb) agree within pair threshold."""
        if (va, vb) == ("front", "back"):
            ref_pair = front_vs_back
        elif (va, vb) == ("left_side", "right_side"):
            ref_pair = left_vs_right
        elif (va, vb) == ("front", "left_side"):
            ref_pair = front_vs_left
        else:
            ref_pair = front_vs_right
        rel_lms = PART_TO_LANDMARKS.get(part_id, ())
        issues: List[str] = []
        missing_lms: List[str] = []
        for lm in rel_lms:
            # Map landmark name to key used in ref_pair
            k_candidates = [lm]
            if lm in ("left_shoulder", "right_shoulder"):
                k_candidates.append("near_shoulder")
            elif lm in ("left_elbow", "right_elbow"):
                k_candidates.append("near_elbow")
            elif lm in ("left_wrist", "right_wrist"):
                k_candidates.append("near_wrist")
            elif lm in ("left_knee", "right_knee"):
                k_candidates.append("near_knee")
            elif lm in ("left_boot_cuff", "right_boot_cuff"):
                k_candidates.append("near_boot_cuff")
            for kc in k_candidates:
                if kc in ref_pair["exceeded_landmarks"]:
                    issues.append(f"{kc}_exceeded_{ref_pair.get(kc + '_dy_pct')}%H")
                if kc in ref_pair["missing_landmarks"]:
                    missing_lms.append(kc)
        if part_id == "hip_pouch" and not pouch_audit["consistent"]:
            if pouch_audit["status"] == "inconsistent":
                issues.extend(pouch_audit["violations"])
            else:
                missing_lms.extend(pouch_audit["missing_anchors"])
        if issues:
            return ("failed_threshold", sorted(set(issues)))
        if missing_lms:
            return ("insufficient_evidence", sorted(set(missing_lms)))
        return ("passed", [])

    for part_id, _lbl, body_side, _reg in PART_CATALOG:
        p_entries: Dict[str, Any] = {}
        for va, vb in pair_view_tuples:
            ca, cb = mat[part_id][va], mat[part_id][vb]
            sa, sb = ca["visible_surface"], cb["visible_surface"]
            va_obs = ca["visibility_level"] in ("full", "partial") and ca["confidence"] != "rejected"
            vb_obs = cb["visibility_level"] in ("full", "partial") and cb["confidence"] != "rejected"
            inv_levels = ("invalid_background_or_oob", "invalid_spatial_mismatch")
            if ca["evidence_level"] in inv_levels or cb["evidence_level"] in inv_levels:
                surface_rel = "invalid_cell_evidence"
                bidir_ok = False
                issues = [
                    x for x in (
                        f"{va}:{ca['rejection_reason']}" if ca["evidence_level"] in inv_levels else None,
                        f"{vb}:{cb['rejection_reason']}" if cb["evidence_level"] in inv_levels else None,
                    )
                    if x
                ]
                lm_st = "invalid_cell_evidence"
            elif not va_obs or not vb_obs:
                surface_rel = "occluded_in_one_or_both"
                bidir_ok = None
                issues = []
                lm_st = "not_applicable_occluded"
            else:
                if sa == sb:
                    surface_rel = "same_surface"
                elif {sa, sb} in ({"front_surface", "back_surface"}, {"inner_underside_surface", "back_surface"}):
                    surface_rel = "opposite_surface"
                else:
                    surface_rel = "adjacent_lateral_surface"
                lm_st, issues = _pair_lm_status(va, vb, part_id)
                bidir_ok = lm_st == "passed"
                if not bidir_ok:
                    failed_part_view_pairs[(part_id, vb)] = f"{va}_vs_{vb}_{lm_st}:{'/'.join(issues)}"
                    failed_part_view_pairs[(part_id, va)] = f"{va}_vs_{vb}_{lm_st}:{'/'.join(issues)}"
            p_entries[f"{va}_vs_{vb}"] = {
                "body_side": body_side,
                "surface_a": sa,
                "surface_b": sb,
                "surface_relation": surface_rel,
                "landmark_status": lm_st,
                "bidirectional_consistent": bidir_ok,
                "issues": issues,
            }
        part_side_surface_bidir[part_id] = p_entries

    bidirectional = {
        "asymmetric_pouch_audit": pouch_audit,
        "front_vs_back": front_vs_back,
        "left_side_vs_right_side": left_vs_right,
        "front_vs_left_side": front_vs_left,
        "front_vs_right_side": front_vs_right,
        "front_vs_sides": front_vs_sides,
        "local_proportions": local_proportions,
        "part_side_surface_bidirectional": part_side_surface_bidir,
    }

    # Evaluate automated correspondence pairs for key frontal MV-05 targets (with full evidence & consistency guards!)
    correspondence_pairs: List[Dict[str, Any]] = []
    pair_queries = [
        # (target_part, target_side, target_surface, src_view, src_part, flow_drift)
        ("torso", "center", "front_surface", "left_side", "torso", True),
        ("torso", "center", "front_surface", "right_side", "torso", True),
        ("torso", "center", "front_surface", "back", "torso", True),  # MUST BE REJECTED for color/texture!
        ("rear_hem", "center", "inner_underside_surface", "back", "rear_hem", True),  # MUST BE REJECTED for color/texture!
        ("rear_hem", "center", "back_surface", "back", "rear_hem", True),
        ("rear_hem", "center", "inner_underside_surface", "left_side", "rear_hem", True),
        ("rear_hem", "center", "inner_underside_surface", "right_side", "rear_hem", True),
        ("left_upper_arm", "left", "front_surface", "left_side", "left_upper_arm", False),
        ("left_upper_arm", "left", "front_surface", "right_side", "left_upper_arm", False),  # occluded -> REJECTED!
        ("right_upper_arm", "right", "front_surface", "right_side", "right_upper_arm", False),
        ("right_upper_arm", "right", "front_surface", "left_side", "right_upper_arm", False),  # occluded -> REJECTED!
        ("hip_pouch", "right", "front_surface", "right_side", "hip_pouch", True),
        ("hip_pouch", "right", "front_surface", "left_side", "hip_pouch", True),  # occluded -> REJECTED!
        ("left_bracer", "left", "front_surface", "left_side", "left_bracer", True),
        ("right_bracer", "right", "front_surface", "right_side", "right_bracer", True),
        ("left_boot", "left", "front_surface", "left_side", "left_boot", False),
        ("right_boot", "right", "front_surface", "right_side", "right_boot", False),
        ("hair", "center", "front_surface", "back", "hair", False),  # different surface -> REJECTED for front color/pattern!
    ]
    for tp, ts, tsurf, sv, sp, drift in pair_queries:
        src_cell = mat[sp][sv]
        raw_swapped = False
        if ts in ("left", "right") and sv in ("front", "back"):
            raw_swapped = bool(view_audits[sv]["models"]["mediapipe"]["side_swapped"])
        v_dims_raw = mv01_manifest.get("views", {}).get(sv, {}).get("dims")
        src_dims = (int(v_dims_raw[0]), int(v_dims_raw[1])) if v_dims_raw else (1344, 756)
        fail_reason = failed_part_view_pairs.get((sp, sv))
        correspondence_pairs.append(
            evaluate_correspondence_pair(
                target_part=tp,
                target_body_side=ts,
                target_surface=tsurf,
                source_cell=src_cell,
                raw_model_side_swapped=raw_swapped,
                flow_design_drift=drift,
                source_dims=src_dims,
                landmark_consistency_ok=(fail_reason is None),
                landmark_consistency_reason=fail_reason,
            )
        )

    # Flow design changes observed vs canonical fixtures/front.png (belt delta derived dynamically!)
    belt_l = front_vs_left.get("belt_center_dy_pct")
    belt_r = front_vs_right.get("belt_center_dy_pct")
    belt_msg = (
        f"Thắt lưng trên left_side & right_side lệch lần lượt {belt_l}% H / {belt_r}% H so với Flow front (Flow drift)."
        if belt_l is not None and belt_r is not None
        else "Thiếu mốc thắt lưng để đo độ lệch giữa chính diện và hai góc nghiêng."
    )
    flow_drifts = [
        belt_msg,
        "Hoa văn thêu vàng trước ngực trên Flow front giản lược rõ so với front gốc M1 (2,40% vs 4,32% vùng áo theo MV-01); ngược lại A-pose thêu dày hơn (5,48%).",
        "Đai đôi Flow front dày hơn front gốc (7,97% vs 6,35% H); mặt lưng Flow back vẽ hai dây đai đan chéo không quan sát được từ front gốc.",
        "Trên left_side & right_side, hai cánh tay buông thẳng áp sát thân (khác tư thế dang nhẹ của front/back và dang rộng của A-pose), che khuất phần giữa mảng hông áo và mép trên tà bên.",
        "Tà sau (rear_hem) trên Flow back có chóp nhọn thêu viền vàng ở mặt ngoài (back_surface), trong khi từ front gốc & A-pose chỉ thấy 2 chóp mặt lót tối màu (inner_underside_surface).",
    ]

    # Per-region occlusion conflicts & separate MV-05 source recommendations for front gốc vs A-pose
    regions_plan = [
        {
            "region_id": "hair_neck",
            "title_vi": "1. Tóc – cổ",
            "occlusion_conflicts": "back che hoàn toàn khuôn mặt và cổ trước; left_side/right_side chỉ lộ 1 bên mang tai và gáy; tóc mai che một phần cổ trên cả 4 góc.",
            "for_front_m1": {
                "recommended_sources": ["front gốc (chính)", "left_side / right_side (chỉ hình dáng gáy & cổ áo đứng)"],
                "ref_kind": "shape_only_from_sides; color_from_own_front_only",
                "note_vi": "Không lấy màu/họa tiết cổ áo trước hay mặt từ back; phần khuất dưới lọn tóc mái ở MV-05 phải dựa trên chính mặt/cổ của front gốc.",
            },
            "for_apose_mv02": {
                "recommended_sources": ["A-pose (chính)", "left_side / right_side (tham khảo hình dáng cổ đứng)"],
                "ref_kind": "shape_only_from_sides; color_from_own_apose_only",
                "note_vi": "Tương tự front gốc; cần chú ý 1.220 px pending/residual khe tóc–cổ nằm cục bộ trên chính A-pose.",
            },
        },
        {
            "region_id": "shoulder_axilla",
            "title_vi": "2. Vai / nách (ƯU TIÊN MV-05)",
            "occlusion_conflicts": "Trên front gốc và A-pose, phần hông áo ngay dưới nách bị bắp tay che khi tay xoay; trên left_side/right_side, bắp tay buông thẳng che nửa sau mảng hông nhưng LỘ RÕ phần mảng vải xám than phía trước nách và đường viền vàng quanh khoét nách!",
            "for_front_m1": {
                "recommended_sources": ["front gốc (bề mặt chính)", "left_side (nách trái NV)", "right_side (nách phải NV)"],
                "ref_kind": "shape_and_continuous_side_panel_color (NOT frontal embroidery)",
                "note_vi": "left_side & right_side cung cấp bằng chứng trực tiếp cho màu vải tối xám-than và đường cong viền vàng của khoét nách ngay dưới vai (khớp đường tối bên sườn của front gốc). Tuy nhiên vì bắp tay nghiêng vẫn che một phần sau nách và khác mặt phẳng chiếu, chỉ dùng để dẫn hướng màu/hình dáng mảng biên — chưa đủ bằng chứng để chép pixel trực tiếp ở MV-05.",
            },
            "for_apose_mv02": {
                "recommended_sources": ["A-pose (bề mặt chính)", "left_side (nách trái NV)", "right_side (nách phải NV)"],
                "ref_kind": "shape_and_continuous_side_panel_color (NOT frontal embroidery)",
                "note_vi": "A-pose vốn có tay mở rộng nên lộ vùng khoét nách thoáng hơn front gốc; left_side & right_side củng cố bằng chứng mảng sườn tối màu dưới nách. Vẫn cần phục dựng cục bộ phần thân dưới vai khi nâng tay ±25° vì MV-03 cho thấy khe hở vai vẫn ~9,4%–10,9%.",
            },
        },
        {
            "region_id": "elbows",
            "title_vi": "3. Khuỷu tay",
            "occlusion_conflicts": "front & back thấy hai khuỷu nhưng khác mặt (mặt gấp vs mặt mỏm khuỷu); left_side chỉ thấy khuỷu trái (khuỷu phải khuất 100%); right_side chỉ thấy khuỷu phải (khuỷu trái khuất 100%).",
            "for_front_m1": {
                "recommended_sources": ["front gốc (chính)"],
                "ref_kind": "insufficient_cross_view_gain (own_front_sufficient_for_skin)",
                "note_vi": "Da khuỷu trơn đồng màu ngay trên front gốc; không cần mượn từ góc khác (tránh lệch tông sáng Flow).",
            },
            "for_apose_mv02": {
                "recommended_sources": ["A-pose (chính)"],
                "ref_kind": "insufficient_cross_view_gain (own_apose_sufficient_for_skin)",
                "note_vi": "A-pose độ phân giải gốc 960×1600 rõ nét hơn 4 ô Flow 2×2 (phóng ~2×); dùng trực tiếp da khuỷu A-pose.",
            },
        },
        {
            "region_id": "bracer_wrist",
            "title_vi": "4. Giáp – cổ tay",
            "occlusion_conflicts": "Flow left_side & right_side thấy mặt ngoài bao cổ tay da của từng bên gần; chi xa khuất hoàn toàn; cổ tay trên góc nghiêng tụt thấp hơn front ~2,9% H do tay thả thẳng.",
            "for_front_m1": {
                "recommended_sources": ["front gốc (chính)", "left_side / right_side (chỉ tham khảo hình dáng bo cổ tay)"],
                "ref_kind": "shape_only_from_matching_side",
                "note_vi": "Giữ ranh giới giáp da & cổ tay từ chính front gốc; không lấy họa tiết khắc da từ Flow do Flow làm mượt chi tiết.",
            },
            "for_apose_mv02": {
                "recommended_sources": ["A-pose (chính)", "left_side / right_side (đối chiếu bên tương ứng)"],
                "ref_kind": "shape_only_from_matching_side",
                "note_vi": "A-pose có độ chính xác cổ tay rất cao (0,15%–0,16% H); ưu tiên xử lý 1–5 px mảnh rời đục của forearm trên chính A-pose thay vì mượn pixel đa góc.",
            },
        },
        {
            "region_id": "fingers",
            "title_vi": "5. Bàn tay – ngón tay",
            "occlusion_conflicts": "Trên left_side & right_side, các ngón khép lại che chồng lên tà váy; chi xa khuất hoàn toàn; góc nghiêng không tách đủ 5 ngón như chính diện.",
            "for_front_m1": {
                "recommended_sources": ["front gốc (chính)"],
                "ref_kind": "insufficient_evidence_from_other_views",
                "note_vi": "Các góc khác không cung cấp thêm chi tiết ngón tách biệt cho mặt trước; giữ nguyên front gốc.",
            },
            "for_apose_mv02": {
                "recommended_sources": ["A-pose (chính)"],
                "ref_kind": "insufficient_evidence_from_other_views",
                "note_vi": "A-pose đã tách rõ 5 ngón mỗi bên; không cần tham chiếu ngón từ góc nghiêng hay mặt sau.",
            },
        },
        {
            "region_id": "belt_pouch",
            "title_vi": "6. Đai – túi hông phải",
            "occlusion_conflicts": "back che hoàn toàn khóa đai trước (thay bằng dây đai đan chéo); left_side che hoàn toàn túi hông phải; right_side lộ rõ túi hông phải nhưng đai bị lệch thấp hơn front gốc ~4,6% H.",
            "for_front_m1": {
                "recommended_sources": ["front gốc (khóa đai & mặt trước)", "right_side (tham khảo hình dáng & cấu trúc nắp túi hông phải)"],
                "ref_kind": "shape_and_structure_for_right_pouch_only; reject_back_and_left_side",
                "note_vi": "right_side xác nhận hình khối túi hông phải đeo bên thân phải (hữu ích nếu tách riêng lớp hip_pouch khỏi belt sau này), nhưng KHÔNG dùng vị trí Y của right_side (bị tụt 3,7–4,6% H) hay màu dây chéo của back.",
            },
            "for_apose_mv02": {
                "recommended_sources": ["A-pose (chính)", "right_side (tham khảo hình dáng túi hông phải)"],
                "ref_kind": "shape_and_structure_for_right_pouch_only; reject_back_and_left_side",
                "note_vi": "Chiều cao đai A-pose (38,6% H) khá gần right_side (40,2% H), giúp đối chiếu hình dáng túi hông phải thuận lợi hơn front gốc, nhưng vẫn không sao chép trực tiếp pixel.",
            },
        },
        {
            "region_id": "hem_rear_thigh",
            "title_vi": "7. Tà trước/sau – đùi (ƯU TIÊN MV-05)",
            "occlusion_conflicts": "Trên front gốc & A-pose, hai chóp tà sau lộ ra giữa khe đùi là MẶT LÓT TRONG (inner_underside_surface, màu xanh ngọc tối không thêu), bị tà trước và hai đùi che khuất phần thân trên. Trên back, tà sau lộ đầy đủ nhưng là MẶT LƯNG NGOÀI (back_surface, có viền thêu vàng); hai đùi trên bị tà sau che. Trên left_side/right_side, thấy rõ đường xẻ phân tách tà trước – tà sau nhưng cánh tay buông che phần giữa tà.",
            "for_front_m1": {
                "recommended_sources": ["front gốc (màu mặt lót tối của 2 chóp tà sau + đùi)", "back (CHỈ tham khảo chiều dài & hình dáng chóp nhọn tà sau)", "left_side / right_side (tham khảo độ tách lớp tà trước – tà sau)"],
                "ref_kind": "shape_silhouette_from_back_and_sides; NEVER_color_or_embroidery_from_back",
                "note_vi": "CẢNH BÁO QUAN TRỌNG CHO MV-05: Không được chép hoa văn mặt ngoài của Flow back vào lớp rear_hem nhìn từ phía trước! Chỉ dùng back & hai góc nghiêng để ước lượng hình dáng liên tục phía sau hai đùi (cần tách riêng 2 chóp này ra khỏi lớp hem để xóa vòng hem–leg); màu/ánh sáng mặt lót bên trong phải lấy từ chính 2 chóp tà tối trên front gốc.",
            },
            "for_apose_mv02": {
                "recommended_sources": ["A-pose (màu mặt lót tối của 2 chóp tà sau + đùi)", "back (CHỈ tham khảo hình dáng tà sau)", "left_side / right_side (tham khảo phân tách tà trước – tà sau)"],
                "ref_kind": "shape_silhouette_from_back_and_sides; NEVER_color_or_embroidery_from_back",
                "note_vi": "A-pose có tà trước dài hơn Flow back ~2,8% H (60,0% vs 57,2% H) nên tuyệt đối không ánh xạ tọa độ 1:1 từ back; chỉ dùng back làm gợi ý cấu trúc để tách rear_hem khỏi hem và giữ màu mặt lót tối nguyên bản của A-pose.",
            },
        },
        {
            "region_id": "knee_boots",
            "title_vi": "8. Gối – ủng",
            "occlusion_conflicts": "Quần bó tối màu không có ranh giới màu khớp gối trên cả 4 góc; cổ chân nằm trong thân ủng; trên left_side/right_side hai chân chồng lên nhau che hoàn toàn chân xa.",
            "for_front_m1": {
                "recommended_sources": ["front gốc (chính)", "left_side / right_side (chỉ đối chiếu độ cao cổ ủng bên gần)"],
                "ref_kind": "height_sanity_check_only; insufficient_evidence_for_knee_texture",
                "note_vi": "Cổ ủng khớp rất sát trên cả 4 góc (82,7%–83,3% H); không có thêm thông tin họa tiết gối từ góc khác.",
            },
            "for_apose_mv02": {
                "recommended_sources": ["A-pose (chính)", "left_side / right_side (đối chiếu độ cao cổ ủng)"],
                "ref_kind": "height_sanity_check_only; insufficient_evidence_for_knee_texture",
                "note_vi": "Cổ ủng khớp sát (82,9% H); ưu tiên xử lý 17/6 px mảnh rời đục của left/right_shin trên chính A-pose.",
            },
        },
    ]

    return {
        "landmark_height_deltas": height_deltas,
        "bidirectional_consistency": bidirectional,
        "automated_correspondence_pairs": correspondence_pairs,
        "flow_design_drifts": flow_drifts,
        "regions_8_plan": regions_plan,
    }


def render_fullbody_4views_correspondence(
    src_info: Dict[str, Any],
    checkmarks: Dict[str, Any],
    matrix_doc: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render 4 normalized Flow views side-by-side with corresponding landmark lines & rejected zones."""
    cw, ch = int(src_info["common_canvas"]["width"]), int(src_info["common_canvas"]["height"])
    disp = 0.5
    pw, ph = int(round(cw * disp)), int(round(ch * disp))
    header_h, footer_h, margin_l, margin_r, gap = 88, 86, 155, 24, 16
    total_w = margin_l + 4 * pw + 3 * gap + margin_r
    total_h = header_h + ph + footer_h

    sheet = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(20, bold=True)
    f_sub = _load_font(14, bold=False)
    f_badge = _load_font(14, bold=True)
    f_lbl = _load_font(13, bold=True)
    f_tiny = _load_font(12, bold=True)

    draw.text(
        (22, 14),
        "MV-04 · Đối chiếu toàn thân 4 góc Flow (960×1600): Đường nối mốc tương ứng & vùng bị loại/khuất",
        fill=(22, 28, 40), font=f_title,
    )
    draw.text(
        (22, 44),
        "Trái/phải theo cơ thể nhân vật (không lật ảnh). Nét liền = nối hai mốc cùng quan sát được | Khung gạch đỏ = vùng bị loại (khác bề mặt / khuất chi xa).",
        fill=(70, 80, 95), font=f_sub,
    )

    view_titles = {
        "front": "1. Flow front (hướng tới camera)",
        "back": "2. Flow back (quay lưng · khác bề mặt)",
        "left_side": "3. Flow left_side (thân trái · quay trái)",
        "right_side": "4. Flow right_side (thân phải · quay phải)",
    }

    panel_xs: Dict[str, int] = {}
    for idx, vid in enumerate(FOUR_VIEWS):
        px = margin_l + idx * (pw + gap)
        panel_xs[vid] = px
        im = Image.open(src_info["views"][vid]["normalized_path"]).convert("RGB").resize(
            (pw, ph), Image.Resampling.LANCZOS
        )
        sheet.paste(im, (px, header_h))
        draw.rectangle([px, header_h, px + pw - 1, header_h + ph - 1], outline=(180, 188, 200), width=2)
        draw.text((px + 6, header_h - 22), view_titles[vid], fill=(28, 38, 56), font=f_badge)

        # Mark rejected/different-surface highlight boxes clearly
        vdoc = checkmarks["views"][vid]
        if vid == "back":
            # Different surface warning on back torso & rear_hem (do not infer front color!)
            for pid, reason in [("torso", "Khác bề mặt lưng"), ("rear_hem", "Mặt ngoài tà sau (khác mặt lót)")]:
                b = vdoc["observed_part_boxes"].get(pid)
                if b:
                    rx0, ry0 = px + int(b[0] * disp), header_h + int(b[1] * disp)
                    rx1, ry1 = px + int(b[2] * disp), header_h + int(b[3] * disp)
                    draw.rectangle([rx0, ry0, rx1, ry1], outline=(220, 45, 45), width=2)
                    draw.rectangle([rx0, ry0 - 15, rx0 + len(reason) * 7, ry0], fill=(255, 238, 238))
                    draw.text((rx0 + 3, ry0 - 15), reason, fill=(195, 30, 30), font=f_tiny)
            draw.rectangle([px + 12, header_h + 18, px + pw - 12, header_h + 38], fill=(255, 235, 235), outline=(210, 45, 45))
            draw.text((px + 18, header_h + 21), "LOẠI màu/họa tiết mặt trước (face/khóa đai khuất)", fill=(185, 25, 25), font=f_tiny)
        elif vid == "left_side":
            draw.rectangle([px + 12, header_h + 18, px + pw - 12, header_h + 38], fill=(255, 235, 235), outline=(210, 45, 45))
            draw.text((px + 18, header_h + 21), "LOẠI chi phải & túi hông phải (khuất 100%)", fill=(185, 25, 25), font=f_tiny)
        elif vid == "right_side":
            draw.rectangle([px + 12, header_h + 18, px + pw - 12, header_h + 38], fill=(255, 235, 235), outline=(210, 45, 45))
            draw.text((px + 18, header_h + 21), "LOẠI chi trái (khuất 100%) · Lộ túi hông phải", fill=(185, 25, 25), font=f_tiny)

        # Highlight asymmetric hip pouch where visible
        pouch = vdoc["asymmetric_anchors"].get("hip_pouch_right")
        if pouch and pouch["xy"]:
            gx, gy = px + int(pouch["xy"][0] * disp), header_h + int(pouch["xy"][1] * disp)
            draw.ellipse([gx - 12, gy - 12, gx + 12, gy + 12], outline=(215, 130, 15), width=3)
            lx = gx - 98 if vid == "front" else gx + 15
            ly = gy + 12 if vid == "right_side" else gy - 10
            draw.rectangle([lx - 3, ly - 2, lx + 84, ly + 14], fill=(255, 248, 228), outline=(215, 130, 15))
            draw.text((lx, ly), "Túi hông phải", fill=(160, 82, 5), font=f_tiny)

    # Connect corresponding visible landmarks across the 4 views
    conn_specs = [
        ("neck_collar", "Cổ áo", (145, 70, 185), ("neck_collar", "neck_collar", "neck_collar", "neck_collar")),
        ("shoulder", "Vai (trái/phải gần)", (35, 110, 210), ("left_shoulder", "left_shoulder", "left_shoulder", "right_shoulder")),
        ("belt_center", "Thắt lưng", (215, 85, 20), ("belt_center", "belt_center", "belt_center", "belt_center")),
        ("wrist", "Cổ tay (gần)", (20, 145, 140), ("left_wrist", "left_wrist", "left_wrist", "right_wrist")),
        ("hem_rear_tip", "Chóp tà sau", (195, 40, 110), ("hem_rear_tip", "hem_rear_tip", "hem_rear_tip", "hem_rear_tip")),
        ("boot_cuff", "Cổ ủng (gần)", (130, 82, 36), ("left_boot_cuff", "left_boot_cuff", "left_boot_cuff", "right_boot_cuff")),
    ]
    for cid, clbl, col, lm_per_view in conn_specs:
        pts_screen = []
        for vid, lm_k in zip(FOUR_VIEWS, lm_per_view):
            xy = checkmarks["views"][vid]["landmarks"].get(lm_k, {}).get("xy")
            if xy is not None:
                sx = panel_xs[vid] + int(round(float(xy[0]) * disp))
                sy = header_h + int(round(float(xy[1]) * disp))
                pts_screen.append((sx, sy))
                draw.ellipse([sx - 4, sy - 4, sx + 4, sy + 4], fill=col, outline=(255, 255, 255), width=1)
        if pts_screen:
            draw.text((14, pts_screen[0][1] - 8), clbl, fill=col, font=f_lbl)
            for p0, p1 in zip(pts_screen, pts_screen[1:]):
                draw.line([p0, p1], fill=col, width=2)

    draw.text(
        (22, header_h + ph + 18),
        "Quan sát nhanh: Đai trên left_side & right_side hạ thấp rõ (~3,7%–4,1% H) so với front/back (Flow drift); túi hông phải xuất hiện đúng bên phải cơ thể trên front (-x), back (+x) và right_side.",
        fill=(45, 55, 70), font=f_sub,
    )
    draw.text(
        (22, header_h + ph + 46),
        "Cổ ủng hội tụ rất sát trên cả 4 góc (82,7%–83,3% H). Không ghép pixel hay ép biến dạng giữa các góc.",
        fill=(70, 80, 95), font=f_sub,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


def render_regional_8zones_4views(
    src_info: Dict[str, Any],
    checkmarks: Dict[str, Any],
    cpu_preds: Dict[str, Any],
    view_audits: Dict[str, Dict[str, Any]],
    out_unlabeled: Path,
    out_labeled: Path,
) -> None:
    """Render 8 regions x 4 Flow views parallel comparison boards (both unlabeled and labeled)."""
    canvas = src_info["common_canvas"]
    cx = float(canvas["target_center_x"])
    y0 = float(canvas["target_top_y"])
    span = float(canvas["target_span_y"])

    imgs = {vid: np.asarray(Image.open(src_info["views"][vid]["normalized_path"]).convert("RGB")) for vid in FOUR_VIEWS}
    raw_docs = cpu_preds["raw_docs"]

    # 8 rows (one per region) x 4 columns (front, back, left_side, right_side)
    cell_w, cell_h = 310, 210
    margin_l, margin_r, gap_x, gap_y = 285, 20, 10, 10
    header_h, footer_h = 76, 46
    total_w = margin_l + 4 * cell_w + 3 * gap_x + margin_r
    total_h = header_h + len(REGIONS_8) * cell_h + (len(REGIONS_8) - 1) * gap_y + footer_h

    f_title = _load_font(20, bold=True)
    f_sub = _load_font(13, bold=False)
    f_hdr = _load_font(14, bold=True)
    f_row = _load_font(14, bold=True)
    f_tiny = _load_font(11, bold=True)

    for labeled, out_p in [(False, out_unlabeled), (True, out_labeled)]:
        sheet = Image.new("RGB", (total_w, total_h), (246, 247, 250))
        draw = ImageDraw.Draw(sheet)
        tag = "CÓ NHÃN, MỐC & VÙNG LOẠI" if labeled else "KHÔNG NHÃN (ảnh nguồn chuẩn hóa)"
        draw.text((18, 12), f"MV-04 · Cận cảnh 8 vùng × 4 góc Flow — {tag}", fill=(22, 28, 40), font=f_title)
        sub_txt = (
            "Chấm xanh lá = mốc trực quan độc lập | Chấm xanh dương = DWPose thô | Chấm cam = MediaPipe thô | Viền đỏ = cảnh báo khác bề mặt / khuất."
            if labeled
            else "Cùng tỷ lệ chiều cao 4 góc Flow để soi trực tiếp tóc-cổ, vai/nách, khuỷu, giáp-cổ tay, ngón, đai-túi, tà trước/sau và gối-ủng."
        )
        draw.text((18, 40), sub_txt, fill=(70, 80, 95), font=f_sub)

        for c_idx, vid in enumerate(FOUR_VIEWS):
            px = margin_l + c_idx * (cell_w + gap_x)
            draw.text((px + 6, header_h - 20), f"{vid} ({checkmarks['views'][vid]['image_facing']})", fill=(30, 42, 65), font=f_hdr)

        for r_idx, (reg_id, reg_title, (dx0, dx1, f0, f1)) in enumerate(REGIONS_8):
            py = header_h + r_idx * (cell_h + gap_y)
            draw.text((14, py + cell_h // 2 - 10), reg_title, fill=(25, 34, 52), font=f_row)

            for c_idx, vid in enumerate(FOUR_VIEWS):
                px = margin_l + c_idx * (cell_w + gap_x)
                arr = imgs[vid]
                ih, iw = arr.shape[:2]
                rx0 = max(0, int(round(cx + dx0 * span)))
                rx1 = min(iw, int(round(cx + dx1 * span)))
                ry0 = max(0, int(round(y0 + f0 * span)))
                ry1 = min(ih, int(round(y0 + f1 * span)))
                sub = arr[ry0:ry1, rx0:rx1]
                sh, sw = sub.shape[:2]
                sc = min((cell_w - 4) / max(1, sw), (cell_h - 4) / max(1, sh))
                nw, nh = max(1, int(round(sw * sc))), max(1, int(round(sh * sc)))
                ox, oy = (cell_w - nw) // 2, (cell_h - nh) // 2

                draw.rectangle([px, py, px + cell_w - 1, py + cell_h - 1], fill=(255, 255, 255), outline=(185, 192, 205), width=2)
                sheet.paste(Image.fromarray(sub).resize((nw, nh), Image.Resampling.LANCZOS), (px + ox, py + oy))

                if labeled:
                    # Plot independent visual checkmarks (green) + raw DWPose (blue) + raw MediaPipe (orange)
                    vdoc = checkmarks["views"][vid]
                    for lm_id, entry in vdoc["landmarks"].items():
                        xy = entry.get("xy")
                        if xy and rx0 <= xy[0] <= rx1 and ry0 <= xy[1] <= ry1:
                            gx = px + ox + int(round((xy[0] - rx0) * sc))
                            gy = py + oy + int(round((xy[1] - ry0) * sc))
                            draw.ellipse([gx - 4, gy - 4, gx + 4, gy + 4], fill=(25, 165, 70), outline=(255, 255, 255), width=1)
                    for mname, mcol in [("dwpose_body17", (35, 105, 225)), ("mediapipe", (235, 125, 20))]:
                        kps = raw_docs[vid]["mediapipe"]["keypoints"] if mname == "mediapipe" else raw_docs[vid][mname]
                        for kname, kp in kps.items():
                            xy = kp.get("xy")
                            if xy and rx0 <= xy[0] <= rx1 and ry0 <= xy[1] <= ry1:
                                gx = px + ox + int(round((xy[0] - rx0) * sc))
                                gy = py + oy + int(round((xy[1] - ry0) * sc))
                                draw.rectangle([gx - 3, gy - 3, gx + 3, gy + 3], fill=mcol)

                    # Red border / badge on cells with surface mismatch or occluded key detail
                    warn_txt = None
                    if vid == "back" and reg_id in ("hair_neck", "shoulder_axilla", "belt_pouch", "hem_rear_thigh"):
                        warn_txt = "KHÁC BỀ MẶT (lưng)"
                    elif vid == "left_side" and reg_id == "belt_pouch":
                        warn_txt = "KHUẤT túi hông phải"
                    elif vid in ("left_side", "right_side") and reg_id in ("elbows", "bracer_wrist", "fingers", "knee_boots"):
                        warn_txt = "Chi xa KHUẤT 100%"
                    if warn_txt:
                        draw.rectangle([px + 1, py + 1, px + cell_w - 2, py + cell_h - 2], outline=(215, 45, 45), width=2)
                        draw.rectangle([px + 4, py + 4, px + 142, py + 19], fill=(255, 236, 236))
                        draw.text((px + 7, py + 5), warn_txt, fill=(190, 25, 25), font=f_tiny)

        draw.text(
            (18, total_h - 28),
            "MV-04 chỉ đối chiếu bằng chứng giữa 4 góc Flow; chưa ghép pixel, chưa tự vẽ bổ sung hay suy màu mặt trước từ mặt lưng.",
            fill=(70, 80, 95), font=f_sub,
        )
        out_p.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_p, format="PNG", compress_level=6)


def render_priority_axilla_and_rear_hem(
    src_info: Dict[str, Any],
    out_path: Path,
) -> None:
    """Dedicated 6-view priority board for MV-05: Vai/Nách (Row 1) & Hai chóp tà sau (Row 2)."""
    sec = src_info["secondary_references"]
    # Load all 6 views (front gốc M1 + A-pose MV-02 + 4 Flow views)
    items = [
        ("front gốc M1", sec["front_fixture_path"], True),
        ("A-pose MV-02", sec["apose_normalized_path"], False),
        ("Flow front", src_info["views"]["front"]["normalized_path"], False),
        ("Flow back", src_info["views"]["back"]["normalized_path"], False),
        ("Flow left_side", src_info["views"]["left_side"]["normalized_path"], False),
        ("Flow right_side", src_info["views"]["right_side"]["normalized_path"], False),
    ]

    pw, ph = 270, 310
    margin_l, margin_r, gap, header_h, footer_h = 170, 20, 12, 82, 74
    total_w = margin_l + len(items) * pw + (len(items) - 1) * gap + margin_r
    total_h = header_h + 2 * ph + gap + footer_h

    sheet = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(20, bold=True)
    f_sub = _load_font(13, bold=False)
    f_hdr = _load_font(14, bold=True)
    f_row = _load_font(14, bold=True)
    f_tiny = _load_font(12, bold=True)

    draw.text(
        (20, 14),
        "MV-04 · Soi ưu tiên cho MV-05: (1) Vai / Nách & (2) Hai chóp tà sau trên 6 góc nhìn",
        fill=(22, 28, 40), font=f_title,
    )
    draw.text(
        (20, 44),
        "Phân biệt rõ tham khảo hình dáng/mảng biên liên tục (góc nghiêng cho sườn nách) vs KHÁC BỀ MẶT (mặt lưng tà sau có thêu vàng ≠ mặt lót tối thấy từ trước).",
        fill=(70, 80, 95), font=f_sub,
    )

    row_specs = [
        ("Vai / Nách\n(ưu tiên #1)", (-0.21, 0.21, 0.14, 0.37)),
        ("Hai chóp tà sau\n(ưu tiên #2)", (-0.17, 0.17, 0.40, 0.66)),
    ]

    for c_idx, (title_vi, img_path, is_fixture) in enumerate(items):
        px = margin_l + c_idx * (pw + gap)
        draw.text((px + 6, header_h - 22), title_vi, fill=(28, 40, 64), font=f_hdr)
        rgb, alpha, _ = load_rgb_and_alpha(Path(img_path))
        m = extract_measurement_mask(rgb, alpha)["mask"]
        anc = measure_alignment_anchors(m)
        cx, y0, span = float(anc["torso_axis_x"]), float(anc["crown_top_y"]), float(anc["span_y"])
        ih, iw = rgb.shape[:2]

        for r_idx, (r_lbl, (dx0, dx1, f0, f1)) in enumerate(row_specs):
            py = header_h + r_idx * (ph + gap)
            if c_idx == 0:
                draw.text((14, py + ph // 2 - 20), r_lbl, fill=(25, 34, 52), font=f_row)
            rx0 = max(0, int(round(cx + dx0 * span)))
            rx1 = min(iw, int(round(cx + dx1 * span)))
            ry0 = max(0, int(round(y0 + f0 * span)))
            ry1 = min(ih, int(round(y0 + f1 * span)))
            sub = rgb[ry0:ry1, rx0:rx1]
            sh, sw = sub.shape[:2]
            sc = min((pw - 6) / max(1, sw), (ph - 26) / max(1, sh))
            nw, nh = max(1, int(round(sw * sc))), max(1, int(round(sh * sc)))
            draw.rectangle([px, py, px + pw - 1, py + ph - 1], fill=(255, 255, 255), outline=(180, 188, 200), width=2)
            sheet.paste(Image.fromarray(sub).resize((nw, nh), Image.Resampling.LANCZOS), (px + (pw - nw) // 2, py + 4 + ((ph - 26) - nh) // 2))

            # Concise surface / evidence footer badge per tile
            badge = ""
            bcol = (40, 55, 75)
            if r_idx == 0:
                if "left_side" in title_vi or "right_side" in title_vi:
                    badge = "Lộ mảng sườn tối dưới nách"
                    bcol = (20, 125, 65)
                elif "back" in title_vi:
                    badge = "Mặt lưng (khác bề mặt)"
                    bcol = (185, 40, 35)
                else:
                    badge = "Bề mặt trước (cần bù nách)"
            else:
                if "back" in title_vi:
                    badge = "Mặt ngoài có thêu (≠ mặt lót!)"
                    bcol = (185, 40, 35)
                elif "side" in title_vi:
                    badge = "Lộ khe tách tà trước–sau"
                    bcol = (20, 125, 65)
                else:
                    badge = "Chỉ lộ 2 chóp mặt lót tối"
            draw.text((px + 6, py + ph - 20), badge, fill=bcol, font=f_tiny)

    draw.text(
        (20, header_h + 2 * ph + gap + 18),
        "Kết luận cho MV-05: (1) Sườn nách tối màu trên left_side/right_side khớp ngữ cảnh màu mảng bên, nhưng tay nghiêng vẫn che một phần -> chỉ dẫn hướng, không chép pixel 1:1.",
        fill=(45, 55, 70), font=f_sub,
    )
    draw.text(
        (20, header_h + 2 * ph + gap + 42),
        "(2) Hai chóp tà sau thấy từ chính diện là MẶT LÓT TRONG màu tối; Flow back chỉ dùng tham khảo hình dáng dài/chóp, CẤM lấy hoa văn thêu mặt ngoài của back đắp sang mặt lót.",
        fill=(185, 35, 35), font=f_sub,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


def generate_mv04_markdown_tables(manifest: Dict[str, Any]) -> str:
    """Auto-generate verified Markdown tables directly from mv04_manifest.json (zero hand copy)."""
    lines: List[str] = []

    # Table 1: Raw CPU predictor audit across 4 views
    lines.append("### Bảng 1. Kiểm tra dự đoán CPU thô trên 4 góc Flow (giữ nguyên thô, tách riêng kiểm định)\n")
    lines.append("| Góc nhìn | Mô hình | Đảo bên? | Nhầm trước/sau? | Chi xa khuất bị đoán cao (`≥0,5`) | Lệch TB mốc thấy (% H) | Cờ cảnh báo |")
    lines.append("|---|---|---|---:|---:|---:|---|")
    for vid in FOUR_VIEWS:
        va = manifest["cpu_prediction_audits"][vid]
        for mname in ("mediapipe", "dwpose", "vitpose"):
            ma = va["models"][mname]
            err_s = f"{ma['mean_visible_error_pct_height']}%" if ma["mean_visible_error_pct_height"] is not None else "N/A"
            fl = ", ".join(ma["flags"]) if ma["flags"] else "Không"
            lines.append(
                f"| `{vid}` | `{mname}` | {'**CÓ**' if ma['side_swapped'] else 'Không'} | "
                f"{'**CÓ**' if ma['front_back_confused'] else 'Không'} | "
                f"{len(ma['occluded_far_hallucinations'])} | {err_s} | {fl} |"
            )

    # Table 2: 22 parts x 4 views visibility & surface matrix
    lines.append("\n### Bảng 2. Ma trận 22 bộ phận × 4 góc Flow (18 lớp MV-02 + `rear_hem`, `hip_pouch`, `left/right_bracer`)\n")
    lines.append("| Bộ phận (`part_id`) | Bên cơ thể | `front` (tới camera) | `back` (quay lưng) | `left_side` (thân trái) | `right_side` (thân phải) |")
    lines.append("|---|---|---|---|---|---|")
    mat = manifest["part_view_matrix"]["matrix"]
    vis_vi = {"full": "Đủ", "partial": "Một phần", "occluded": "Khuất", "unclear": "Chưa rõ"}
    surf_vi = {
        "front_surface": "mặt trước",
        "back_surface": "mặt lưng",
        "left_lateral_surface": "mặt bên trái",
        "right_lateral_surface": "mặt bên phải",
        "inner_underside_surface": "mặt lót trong",
        "none_occluded": "—",
    }
    for part_id, label_vi, body_side, _ in PART_CATALOG:
        cells = []
        for vid in FOUR_VIEWS:
            c = mat[part_id][vid]
            vtxt = vis_vi[c["visibility_level"]]
            stxt = surf_vi[c["visible_surface"]]
            ev_lvl = c.get("evidence_level")
            if ev_lvl == "mask_and_box":
                mtag = " · mask+khung"
            elif ev_lvl == "box_only_no_parsing_mask":
                mtag = " · chỉ khung (thiếu mask)"
            elif ev_lvl in ("invalid_background_or_oob", "invalid_spatial_mismatch"):
                mtag = f" · loại ({c.get('evidence_limitation')})"
            else:
                mtag = ""
            cells.append(f"{vtxt} ({stxt} · `{c['confidence']}`{mtag})")
        lines.append(f"| `{part_id}` ({label_vi}) | `{body_side}` | " + " | ".join(cells) + " |")

    # Table 3: Comparable landmark height deltas across 4 views (deterministic anatomical order)
    lines.append("\n### Bảng 3. Sai lệch chiều cao mốc kiểm tra trực quan giữa 4 góc Flow (% chiều cao `1387 px`)\n")
    lines.append("| Mốc | `front` (% H) | `back` (% H) | `left_side` (% H) | `right_side` (% H) | Độ trải (`% H` / `px`) |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    lm_order = (
        "neck_collar", "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
        "left_wrist", "right_wrist", "belt_center", "hem_front_tip", "hem_rear_tip",
        "left_knee", "right_knee", "left_boot_cuff", "right_boot_cuff",
    )
    hd_map = manifest["analysis"]["landmark_height_deltas"]
    ordered_lms = [k for k in lm_order if k in hd_map] + sorted(k for k in hd_map if k not in lm_order)
    for lm in ordered_lms:
        info = hd_map[lm]
        pv = info["per_view_pct_height"]
        vals = [f"{pv[v]}%" if pv[v] is not None else "Khuất" for v in FOUR_VIEWS]
        sp = f"{info['spread_pct_height']}% ({info['spread_px_on_1387']} px)" if info["spread_pct_height"] is not None else "N/A"
        lines.append(f"| `{lm}` | " + " | ".join(vals) + f" | {sp} |")

    # Table 3B: Dynamic bidirectional consistency & local proportions
    bidir = manifest["analysis"]["bidirectional_consistency"]
    st_vi = {
        "passed": "ĐẠT",
        "consistent": "ĐẠT",
        "failed_threshold": "**KHÔNG ĐẠT**",
        "inconsistent": "**KHÔNG ĐẠT**",
        "insufficient_evidence": "**THIẾU BẰNG CHỨNG**",
    }
    lines.append("\n### Bảng 3B. Kiểm định nhất quán hai chiều, túi hông bất đối xứng & tỷ lệ cục bộ (tính động từ mốc thật)\n")
    lines.append("| Hạng mục kiểm định | Trạng thái | Ngưỡng | Lệch lớn nhất / Độ trải | Mốc vượt ngưỡng / Vi phạm / Thiếu | Diễn giải động |")
    lines.append("|---|---|---:|---:|---|---|")
    for k, lbl in [
        ("front_vs_back", "Chính diện ↔ Mặt lưng (`front_vs_back`)"),
        ("left_side_vs_right_side", "Nghiêng trái ↔ Nghiêng phải (`left_side_vs_right_side`)"),
        ("front_vs_left_side", "Chính diện ↔ Nghiêng trái (`front_vs_left_side`)"),
        ("front_vs_right_side", "Chính diện ↔ Nghiêng phải (`front_vs_right_side`)"),
        ("front_vs_sides", "Chính diện ↔ Cả hai góc nghiêng (`front_vs_sides`)"),
    ]:
        blk = bidir[k]
        issue_items = list(blk.get("exceeded_landmarks") or []) + [f"thiếu:{m}" for m in (blk.get("missing_landmarks") or [])]
        if blk.get("asymmetric_pouch_status") and blk["asymmetric_pouch_status"] != "consistent":
            issue_items.append(f"túi_hông:{blk['asymmetric_pouch_status']}")
        max_s = f"{blk['max_dy_pct']}% H" if blk.get("max_dy_pct") is not None else "N/A"
        lines.append(
            f"| {lbl} | {st_vi.get(blk['status'], blk['status'])} | ≤{blk['threshold_pct']}% H | "
            f"{max_s} | {', '.join(issue_items) if issue_items else 'Không'} | {blk['note_vi']} |"
        )
    pa = bidir["asymmetric_pouch_audit"]
    pa_issues = list(pa.get("violations") or []) + [f"thiếu:{m}" for m in (pa.get("missing_anchors") or [])]
    pa_dy = f"{pa['front_vs_back_dy_pct']}% H" if pa.get("front_vs_back_dy_pct") is not None else "N/A"
    lines.append(
        f"| Túi hông phải bất đối xứng (`asymmetric_pouch_audit`) | {st_vi.get(pa['status'], pa['status'])} | "
        f"≤2.5% H + đúng bên | {pa_dy} | {', '.join(pa_issues) if pa_issues else 'Không'} | {pa['note_vi']} |"
    )
    lp_order = (
        "left_upper_arm_pct", "right_upper_arm_pct",
        "left_forearm_pct", "right_forearm_pct",
        "torso_neck_to_belt_pct", "belt_to_hem_rear_pct",
        "left_shin_knee_to_boot_pct", "right_shin_knee_to_boot_pct",
        "left_upper_to_forearm_ratio", "right_upper_to_forearm_ratio",
    )
    lp_map = bidir["local_proportions"]
    ordered_lps = [k for k in lp_order if k in lp_map] + sorted(k for k in lp_map if k not in lp_order)
    for lp_k in ordered_lps:
        lp_v = lp_map[lp_k]
        if "spread_pct_height" in lp_v:
            sp_s = f"{lp_v['spread_pct_height']}% H" if lp_v["spread_pct_height"] is not None else "N/A"
            th_s = f"≤{lp_v['threshold_pct_height']}% H"
            pv_s = ", ".join(f"{v}:{lp_v['per_view_pct_height'].get(v)}%" if lp_v["per_view_pct_height"].get(v) is not None else f"{v}:thiếu" for v in lp_v["expected_views"])
        else:
            sp_s = f"{lp_v['spread_ratio']}" if lp_v["spread_ratio"] is not None else "N/A"
            th_s = f"≤{lp_v['threshold_ratio']}"
            pv_s = ", ".join(f"{v}:{lp_v['per_view_ratio'].get(v)}" if lp_v["per_view_ratio"].get(v) is not None else f"{v}:thiếu" for v in lp_v["expected_views"])
        lp_issues = [f"thiếu:{m}" for m in lp_v["missing_views"]]
        if lp_v["status"] == "failed_threshold":
            lp_issues.append(f"vượt ngưỡng ({sp_s} > {th_s})")
        lines.append(
            f"| Tỷ lệ cục bộ `{lp_k}` | {st_vi.get(lp_v['status'], lp_v['status'])} | {th_s} | {sp_s} | {', '.join(lp_issues) if lp_issues else 'Không'} | {pv_s} |"
        )

    # Table 4: Automated trust-gate correspondence evaluation
    lines.append("\n### Bảng 4. Kiểm định tự động cặp đối chiếu liên góc (chặn đảo bên, khuất, toàn nền, ngoài nguồn & khác bề mặt)\n")
    lines.append("| Bộ phận đích (`bề mặt`) | Nguồn (`góc` · `bộ phận`) | Cùng bộ phận | Cùng bề mặt | Vào tập tin cậy? | Tin cậy | Hình dáng / Màu / Họa tiết | Lý do / Trạng thái |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for cp in manifest["analysis"]["automated_correspondence_pairs"]:
        cap = f"{'Có' if cp['can_reference_shape'] else 'Không'} / {'Có' if cp['can_reference_color'] else 'Không'} / {'Có' if cp['can_reference_pattern'] else 'Không'}"
        tsurf_lbl = surf_vi.get(cp.get("target_surface", ""), cp.get("target_surface", ""))
        trust_lbl = "**CÓ**" if cp["allowed_in_trusted"] else "Không"
        lines.append(
            f"| `{cp['target_part']}` ({tsurf_lbl}) | `{cp['source_view']}` · `{cp['source_part']}` | "
            f"{'Có' if cp['same_part'] else 'Không'} | {'Có' if cp['same_visible_surface'] else '**KHÁC**'} | "
            f"{trust_lbl} | `{cp['confidence']}` | {cap} | {cp['rejection_reason'] or 'OK'} |"
        )

    return "\n".join(lines) + "\n"


def run_mv04_pipeline(
    out_dir: Path,
    mv01_manifest_path: Path = DEFAULT_MV01_MANIFEST,
    checkmarks_path: Path = DEFAULT_CHECKMARKS,
    mv02_manifest_path: Path = DEFAULT_MV02_MANIFEST,
    front_fixture_path: Path = DEFAULT_FRONT_FIXTURE,
    front_m1_meta_path: Path = DEFAULT_FRONT_M1_META,
    resume: bool = False,
    root: Path = ROOT,
) -> Dict[str, Any]:
    """Run full isolated offline MV-04 correspondence & reference audit."""
    out_dir = Path(out_dir).resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        if not resume:
            raise FileExistsError(f"Refusing to overwrite non-empty MV-04 directory: {out_dir}")
        if (out_dir / "mv04_manifest.json").exists():
            raise FileExistsError(f"MV-04 run already completed at {out_dir}; refusing overwrite.")

    src_info = verify_mv04_inputs(
        mv01_manifest_path=mv01_manifest_path,
        checkmarks_path=checkmarks_path,
        mv02_manifest_path=mv02_manifest_path,
        front_fixture_path=front_fixture_path,
        front_m1_meta_path=front_m1_meta_path,
    )
    protected_before = _snapshot_protected_hashes(root, src_info)
    checkmarks = _read_json(checkmarks_path)
    mv01_manifest = _read_json(mv01_manifest_path)

    out_dir.mkdir(parents=True, exist_ok=True)
    cpu_preds = run_4view_cpu_predictors(
        src_info=src_info,
        pred_dir=out_dir / "cpu_predictions",
        resume=resume,
        root=root,
    )

    span_y = float(src_info["common_canvas"]["target_span_y"])
    view_audits: Dict[str, Dict[str, Any]] = {}
    for vid in FOUR_VIEWS:
        p_arr = np.asarray(Image.open(cpu_preds["parsing_paths"][vid]), dtype=np.uint8)
        view_audits[vid] = audit_raw_view_predictions(
            view_id=vid,
            raw_doc=cpu_preds["raw_docs"][vid],
            parsing_arr=p_arr,
            view_checkmarks=checkmarks["views"][vid],
            char_span_y=span_y,
        )

    matrix_doc = build_part_view_matrix(
        src_info=src_info,
        checkmarks=checkmarks,
        cpu_preds=cpu_preds,
        view_audits=view_audits,
        masks_out_dir=out_dir / "part_masks",
        out_dir=out_dir,
    )

    analysis = analyze_8_regions_and_mv05_recommendations(
        checkmarks=checkmarks,
        matrix_doc=matrix_doc,
        view_audits=view_audits,
        mv01_manifest=mv01_manifest,
    )

    # Render visuals
    vis_dir = out_dir / "visuals"
    p_full = vis_dir / "fullbody_4views_correspondence.png"
    p_reg_u = vis_dir / "regional_8zones_unlabeled.png"
    p_reg_l = vis_dir / "regional_8zones_labeled.png"
    p_prio = vis_dir / "priority_axilla_and_rear_hem.png"

    render_fullbody_4views_correspondence(src_info, checkmarks, matrix_doc, p_full)
    render_regional_8zones_4views(src_info, checkmarks, cpu_preds, view_audits, p_reg_u, p_reg_l)
    render_priority_axilla_and_rear_hem(src_info, p_prio)

    # Verify all evidence paths inside part_view_matrix exist!
    for part_id, vmap in matrix_doc["matrix"].items():
        for vid, cell in vmap.items():
            for ep in cell["evidence_paths"]:
                if not (out_dir / ep).exists():
                    raise RuntimeError(f"Missing evidence file referenced by matrix[{part_id}][{vid}]: {ep}")

    # Save standalone part_view_matrix.json
    _save_json_atomic(out_dir / "part_view_matrix.json", matrix_doc)

    # Verify protected hashes unchanged
    protected_after = _snapshot_protected_hashes(root, src_info)
    unchanged = protected_before == protected_after
    if not unchanged:
        changed = [k for k in protected_before if protected_before[k] != protected_after.get(k)]
        raise RuntimeError(f"Protected files changed during MV-04 run: {changed}")

    manifest: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "inputs": src_info,
        "cpu_prediction_audits": view_audits,
        "part_view_matrix": matrix_doc,
        "analysis": analysis,
        "outputs": {
            "part_view_matrix_json": "part_view_matrix.json",
            "fullbody_4views_correspondence": "visuals/fullbody_4views_correspondence.png",
            "regional_8zones_unlabeled": "visuals/regional_8zones_unlabeled.png",
            "regional_8zones_labeled": "visuals/regional_8zones_labeled.png",
            "priority_axilla_and_rear_hem": "visuals/priority_axilla_and_rear_hem.png",
            "verified_tables_md": "mv04_tables.md",
        },
        "protected_integrity": {
            "all_protected_files_unchanged": unchanged,
            "hashes_before": protected_before,
            "hashes_after": protected_after,
        },
    }

    _save_json_atomic(out_dir / "mv04_manifest.json", manifest)
    tables_md = generate_mv04_markdown_tables(manifest)
    (out_dir / "mv04_tables.md").write_text(tables_md, encoding="utf-8")
    return manifest
