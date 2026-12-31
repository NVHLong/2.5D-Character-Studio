"""CLI runner for M2-03 continuous AnimationPlayer verification on the M2-02 `front` rig."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.m2_03_anim import (
    DEFAULT_M2_02_MANIFEST,
    finalize_m2_03_after_godot,
    prepare_m2_03_run,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M2-03 front AnimationPlayer continuous motion pipeline.")
    ap.add_argument("--out-dir", required=True, help="Isolated output directory under runs/m2-03/<id>/")
    ap.add_argument("--m2-02-manifest", default=str(DEFAULT_M2_02_MANIFEST))
    ap.add_argument("--prepare-only", action="store_true")
    ap.add_argument("--verify-godot-only", action="store_true")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    if args.verify_godot_only:
        try:
            m = finalize_m2_03_after_godot(out_dir, m2_02_manifest_path=Path(args.m2_02_manifest))
        except Exception as exc:
            print(f"[M2-03][FAILED] Kiểm định nghiệm thu không đạt: {exc}", file=sys.stderr)
            return 1
        ev = m["evaluation"]
        print(f"[M2-03] Đã đối soát đầu ra AnimationPlayer Godot thật -> {m['out_dir']}")
        print(f"  - Tải lại AnimationLibrary từ đĩa: {ev['library_reloaded_from_disk_ok']} | Đặt lại thủ công vs M2-02: {ev['manual_reset_diff_vs_m2_02_px']} px")
        for cn in ("idle", "arm_raise", "weight_shift"):
            c = ev["clips"][cn]
            print(
                f"  - {cn:12s}: 10 vòng 30/60fps={c['loops_completed_30fps']}/{c['loops_completed_60fps']} | "
                f"trôi 1->10={c['loop1_vs_loop10_bone_drift_60fps_px']}px/{c['loop1_vs_loop10_rgba_diff_px']}px | "
                f"play vs seek={c['play_vs_seek_bone_diff_px']}px/{c['play_vs_seek_rgba_diff_px']}px | "
                f"trượt chân={c['max_foot_slip_60fps_px']}px | cắt={c['max_expanded_border_clip_px']}"
            )
        for tn in ("idle_arm_idle", "idle_weight_idle"):
            t = ev["transitions"][tn]
            print(
                f"  - trans {tn:16s}: max step 30/60fps={t['fps_30']['max_bone_step_px']}/{t['fps_60']['max_bone_step_px']}px | "
                f"return-to-idle 30/60={t['fps_30']['return_window_max_step_px']}/{t['fps_60']['return_window_max_step_px']}px | "
                f"trượt chân={t['max_foot_slip_px']}px | lật={t['total_flipped']}"
            )
        reg = ev["m2_02_live_regression"]
        print(f"  - Hồi quy chạy thật M2-02 (39+25): all_passed={reg['all_passed']} | Chất lượng động trực tiếp: all_passed={ev['live_motion_quality']['all_passed']}")
        print(f"  - Khung tham chiếu lớn hơn 0 cắt: {ev['larger_ref_frame_check']['all_zero_outside_expanded']} | Ca âm bắt đủ: {ev['negative_checks']['all_caught']}")
        print(f"[M2-03] Bảo vệ {m['protected_integrity']['before_count']} tệp nguồn & cảnh cũ: {m['protected_integrity']['all_protected_files_unchanged']}")
        return 0

    try:
        m = prepare_m2_03_run(out_dir, m2_02_manifest_path=Path(args.m2_02_manifest))
    except Exception as exc:
        print(f"[M2-03][FAILED] Chuẩn bị bundle thất bại: {exc}", file=sys.stderr)
        return 1
    print(f"[M2-03] Đã dựng bundle AnimationPlayer ({m['anim_spec_validation']['clip_count']} clip: idle, arm_raise, weight_shift) trong {m['elapsed_prepare_sec']}s -> {m['bundle_dir']}")
    print(f"  - Nhánh lọc viền đùi tùy chọn (tắt mặc định): {m['optional_fringe_branch_stats']}")
    print(f"  - Bảo vệ {m['protected_integrity']['before_count']} tệp nguồn & cảnh cũ: {m['protected_integrity']['all_protected_files_unchanged']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
