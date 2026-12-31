"""CLI runner for M2-03B Universal Part Reconstruction & Multi-Region Boot Verification."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.m2_03b_pipeline import (
    DEFAULT_BENCHMARK_DIR,
    DEFAULT_FIX1_MANIFEST,
    finalize_m2_03b_after_godot,
    prepare_m2_03b_run,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M2-03B Universal Part Reconstruction pipeline.")
    ap.add_argument("--out-dir", required=True, help="Isolated output directory under runs/m2-03b/<id>/")
    ap.add_argument("--fix1-manifest", default=str(DEFAULT_FIX1_MANIFEST))
    ap.add_argument("--benchmark-dir", default=str(DEFAULT_BENCHMARK_DIR))
    ap.add_argument("--prepare-only", action="store_true")
    ap.add_argument("--verify-godot-only", action="store_true")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    if args.verify_godot_only:
        try:
            m = finalize_m2_03b_after_godot(
                out_dir,
                fix1_manifest_path=Path(args.fix1_manifest),
                benchmark_dir=Path(args.benchmark_dir),
            )
        except Exception as exc:
            print(f"[M2-03B][FAILED] Kiểm định nghiệm thu G1-G5 không đạt: {exc}", file=sys.stderr)
            return 1
        g4 = m["g4_evaluation"]
        ws = g4["weighted_three_phase_validation"]["summary"]
        rs = g4["rigid_boot_negative_validation"]["summary"]
        print(f"[M2-03B] Đã hoàn tất nghiệm thu G1-G5 -> {m['out_dir']}")
        print(f"  - G1: {len(m['g1_part_graphs'])} đồ thị hợp lệ (5 benchmark + front_fix1 + 3 mẫu tổng hợp ngoài Character)")
        print(f"  - G2: Bảo toàn nghỉ 0° tắt/bật bản vá vs fix1 = {g4['rest_A_off_vs_fix1_diff_px']}/{g4['rest_B_on_vs_fix1_diff_px']} px | Bảo vệ armor/spear = 0 px")
        print(f"  - G3: {len(m['g3_synthetic_and_real_cuts'])}/9 ca che giả đạt | Giảm hở thật dưới tà & trong ủng: {g4['real_reveal_reduction_ok']}")
        print(f"  - G4: Ủng đa vùng (đế trượt={ws['stance_max_sole_slip_px']}px, cổ ủng sai={ws['stance_max_cuff_tracking_err_px']}px, dịch mục tiêu={ws['stance_max_cuff_rel_sole_disp_px']}px, gót lên={ws['heel_lift_max_rise_px']}px)")
        print(f"  - G4 ca âm ủng cứng: cổ ủng sai={rs['stance_max_cuff_tracking_err_px']}px -> proved_fail={g4['rigid_boot_negative_proved_fail']}")
        print(f"  - G4 hồi quy fix1: {g4['fix1_regression_all_passed']} | Khung rộng 0 cắt: {g4['larger_ref_frame_check']['all_zero_outside_expanded']} | Bảo vệ {m['protected_integrity']['before_count']} tệp: {m['protected_integrity']['all_protected_files_unchanged']}")
        return 0

    try:
        m = prepare_m2_03b_run(
            out_dir,
            fix1_manifest_path=Path(args.fix1_manifest),
            benchmark_dir=Path(args.benchmark_dir),
            resume=bool(args.resume),
        )
    except Exception as exc:
        print(f"[M2-03B][FAILED] Chuẩn bị M2-03B thất bại: {exc}", file=sys.stderr)
        return 1
    print(f"[M2-03B] Đã dựng {len(m['g1_part_graphs'])} đồ thị G1, chạy {len(m['g3_synthetic_and_real_cuts'])} ca che giả G3 & dựng bundle Godot trong {m['elapsed_prepare_sec']}s (RAM {m['peak_ram_prepare_mb']} MB) -> {m['out_dir']}")
    print(f"  - Trạng thái: {m.get('status')} | Tái dùng cache: {m.get('resumed_from_cache')} | Bảo vệ {m['protected_integrity']['before_count']} tệp nguồn & cảnh cũ: {m['protected_integrity']['all_protected_files_unchanged']}")
    if m.get("resume_demotion_reasons"):
        print(f"  - Đã hạ trạng thái từ {m.get('resume_demoted_from')}: {m['resume_demotion_reasons']}")
    if m.get("cache_invalidated_reasons"):
        print(f"  - Đã hủy cache cũ & dựng lại có kiểm chứng: {m['cache_invalidated_reasons']}")
    if m.get("pending_steps"):
        print(f"  - Bước còn thiếu cần chạy lại: {', '.join(m['pending_steps'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
