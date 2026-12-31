"""CLI runner for M2-02 joint seam polish, residual attribution, and expanded 1:1 motion frame in Godot 4.7.2."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.m2_02_rig_polish import (
    DEFAULT_CODEX_SWEEP_POSES,
    DEFAULT_FRONT_M1_META,
    DEFAULT_M2_01_MANIFEST,
    DEFAULT_MV05_MANIFEST,
    finalize_m2_02_after_godot,
    prepare_m2_02_run,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M2-02 front rig polish pipeline (offline CPU).")
    ap.add_argument("--out-dir", required=True, help="Isolated output directory under runs/m2-02/<id>/")
    ap.add_argument("--front-meta", default=str(DEFAULT_FRONT_M1_META))
    ap.add_argument("--mv05-manifest", default=str(DEFAULT_MV05_MANIFEST))
    ap.add_argument("--m2-01-manifest", default=str(DEFAULT_M2_01_MANIFEST))
    ap.add_argument("--codex-sweep", default=str(DEFAULT_CODEX_SWEEP_POSES))
    ap.add_argument("--prepare-only", action="store_true")
    ap.add_argument("--verify-godot-only", action="store_true")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    if args.verify_godot_only:
        m = finalize_m2_02_after_godot(
            out_dir,
            front_meta_path=Path(args.front_meta),
            mv05_manifest_path=Path(args.mv05_manifest),
            m2_01_manifest_path=Path(args.m2_01_manifest),
            codex_sweep_path=Path(args.codex_sweep),
        )
        ev = m["evaluation"]
        vp = m["viewport_spec"]
        bc = ev["variants"]["B_axilla_C_rear_hem"]
        print(f"[M2-02] Hoàn tất đối soát Godot thật -> {m['out_dir']}")
        print(f"  - Khung 1:1 mở rộng: {vp['expanded_canvas_px'][0]}x{vp['expanded_canvas_px'][1]} (offset={vp['rig_origin_offset_px']}) | 0 cắt tham chiếu: {ev['larger_ref_frame_check']['all_zero_outside_expanded']}")
        for gn in ("elbow", "wrist", "knee"):
            gs = bc["joint_group_summary"][gn]
            print(f"  - Khớp {gn:5s}: tổng M2-01->M2-02 = {gs['m2_01_matching_poses_sum_before']} -> {gs['m2_02_matching_poses_sum_after']} px | xấu nhất vùng cũ={gs['worst_old_band_gap_px']} | live_seam xấu nhất={gs['worst_live_seam_gap_px']}")
        print(f"  - Codex sweep B+C: sym_max={ev['codex_sweep']['B_axilla_C_rear_hem']['symmetric_11_pair_max_diff_px']} | peak_diff={ev['codex_sweep']['B_axilla_C_rear_hem']['peak_vs_dual_arm_combo_diff_px']} | rest_drift={ev['codex_sweep']['B_axilla_C_rear_hem']['return_to_rest_diff_px']}")
        print(f"[M2-02] Bảo vệ {m['protected_integrity']['before_count']} tệp nguồn & cảnh cũ: {m['protected_integrity']['all_protected_files_unchanged']}")
        return 0

    m = prepare_m2_02_run(
        out_dir,
        front_meta_path=Path(args.front_meta),
        mv05_manifest_path=Path(args.mv05_manifest),
        m2_01_manifest_path=Path(args.m2_01_manifest),
        codex_sweep_path=Path(args.codex_sweep),
    )
    vp = m["viewport_spec"]
    rs = m["residual_classification"]
    print(f"[M2-02] Đã dựng bundle ({m['validation']['bone_count']} Bone2D, {m['validation']['mesh_count']} mesh, {m['pose_count']} pose + {m['codex_sweep_count']} sweep) trong {m['elapsed_prepare_sec']}s -> {m['bundle_dir']}")
    print(f"  - Khung mở rộng 1:1: {vp['expanded_canvas_px'][0]}x{vp['expanded_canvas_px'][1]} (offset={vp['rig_origin_offset_px']}, AABB={vp['deformed_mesh_aabb_canonical']})")
    print(f"  - Residual: {rs['orig_residual_px']} gốc = {rs['assigned_to_moving_layers_px']} gán + {rs['residual_uncertain_px']} bất định (mất={rs['lost_pixels']}, trùng={rs['duplicate_pixels']})")
    print(f"  - Bảo vệ {m['protected_integrity']['before_count']} tệp nguồn & cảnh cũ: {m['protected_integrity']['all_protected_files_unchanged']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
