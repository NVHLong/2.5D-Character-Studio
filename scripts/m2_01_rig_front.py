"""CLI runner for M2-01 experimental 2D Skeleton2D rig for canonical `front` in Godot 4.7.2."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.m2_01_rig import (
    DEFAULT_FRONT_M1_META,
    DEFAULT_MV05_MANIFEST,
    finalize_m2_01_after_godot,
    prepare_m2_01_run,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M2-01 front Skeleton2D/Bone2D rig pipeline (offline CPU).")
    ap.add_argument("--out-dir", required=True, help="Isolated output directory under runs/m2-01/<id>/")
    ap.add_argument("--front-meta", default=str(DEFAULT_FRONT_M1_META), help="Path to front M1 metadata.json")
    ap.add_argument("--mv05-manifest", default=str(DEFAULT_MV05_MANIFEST), help="Path to MV-05 mv05_manifest.json")
    ap.add_argument("--prepare-only", action="store_true", help="Prepare bundle & rig_spec/meshes before running Godot.")
    ap.add_argument("--verify-godot-only", action="store_true", help="Verify Godot renders & traces, build visuals and tables.")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    if args.verify_godot_only:
        m = finalize_m2_01_after_godot(
            out_dir,
            front_meta_path=Path(args.front_meta),
            mv05_manifest_path=Path(args.mv05_manifest),
        )
        ev = m["evaluation"]
        cv = ev["cross_variant_rest_0deg_diff"]
        print(f"[M2-01] Đã đối soát đầu ra Godot thật -> {m['out_dir']}")
        print(f"  - Khớp nghỉ 0° giữa 3 biến thể (A vs B / A vs B+C): {cv['A_split_vs_B_full_px']} / {cv['A_split_vs_B_axilla_C_rear_hem_px']} px")
        for vid in ("A_split", "B_full", "B_axilla_C_rear_hem"):
            vd = ev["variants"][vid]
            ri = vd["rest_integrity"]
            rh = vd["rig_health"]
            sh_l = vd["poses"]["left_shoulder_+25"]["joint_gap_px"]
            th_l = vd["poses"]["left_thigh_abduct_+20"]["revealed_bg_behind_thigh_px"]
            rh_s = vd["poses"]["rear_hem_sway_+12"]["near_gap_px"]
            print(
                f"  - {vid:19s}: rest_op_diff={ri['godot_opaque_diff_vs_raw_px']} | "
                f"drift={ri['drift_after_cycle_rgba_px']}px | flip/deg/unb/dbl="
                f"{rh['total_flipped_triangles']}/{rh['total_degenerate_triangles']}/"
                f"{rh['total_unbound_vertices']}/{rh['total_double_transform_meshes']} | "
                f"vai+25={sh_l} | dui+20={th_l} | ta_sau+12={rh_s}"
            )
        print(f"[M2-01] Bảo vệ {m['protected_integrity']['before_count']} tệp nguồn & cảnh cũ: {m['protected_integrity']['all_protected_files_unchanged']}")
        return 0

    m = prepare_m2_01_run(
        out_dir,
        front_meta_path=Path(args.front_meta),
        mv05_manifest_path=Path(args.mv05_manifest),
    )
    print(f"[M2-01] Đã dựng bundle rig ({m['rig_spec']['bone_count']} Bone2D, {m['validation']['mesh_count']} mesh, {m['pose_count']} pose) trong {m['elapsed_prepare_sec']}s -> {m['bundle_dir']}")
    print(f"[M2-01] Kiểm tra cấu trúc rig: valid={m['validation']['valid']}")
    print(f"[M2-01] Bảo vệ {m['protected_integrity']['before_count']} tệp nguồn & cảnh cũ: {m['protected_integrity']['all_protected_files_unchanged']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
