"""CLI entrypoint for MV-05 · Phục dựng vùng bị che bằng tham chiếu đa góc.

Example:
    python -B -X utf8 scripts/mv05_multiview_recovery.py --out-dir runs/mv-05/20261230-mv05-final/run_1
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.mv05_multiview_recovery import (
    DEFAULT_APOSE_MV02_MANIFEST,
    DEFAULT_FRONT_M1_META,
    DEFAULT_MV04_MANIFEST,
    finalize_mv05_godot_verification,
    run_mv05_pipeline,
)


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="MV-05 · Thử nghiệm phục dựng vùng bị che (A/B/C) bằng tham chiếu hình dáng đa góc trên CPU ngoại tuyến."
    )
    p.add_argument("--out-dir", required=True, help="Thư mục xuất MV-05 mới (từ chối ghi đè).")
    p.add_argument("--mv04-manifest", default=str(DEFAULT_MV04_MANIFEST))
    p.add_argument("--front-m1-meta", default=str(DEFAULT_FRONT_M1_META))
    p.add_argument("--apose-manifest", default=str(DEFAULT_APOSE_MV02_MANIFEST))
    p.add_argument("--skip-godot", action="store_true")
    p.add_argument("--verify-godot-only", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    args = build_parser().parse_args(argv)
    if args.verify_godot_only:
        m = finalize_mv05_godot_verification(Path(args.out_dir))
    else:
        m = run_mv05_pipeline(
            out_dir=Path(args.out_dir),
            mv04_manifest_path=Path(args.mv04_manifest),
            front_m1_meta_path=Path(args.front_m1_meta),
            apose_mv02_manifest_path=Path(args.apose_manifest),
            skip_godot=bool(args.skip_godot),
        )
    print(f"[MV-05] Hoàn tất trong {m['elapsed_seconds']}s -> {Path(args.out_dir).resolve()}")
    for tid in ("front_m1", "apose_mv02"):
        ax = m["targets"][tid]["axilla"]
        rh = m["targets"][tid]["rear_hem"]
        glA = ax["motion_A"]["arms"]["left"]["angles"]["+25"]["joint_gap_px"]
        glB = ax["motion_B"]["arms"]["left"]["angles"]["+25"]["joint_gap_px"]
        glC = ax["motion_C"]["arms"]["left"]["angles"]["+25"]["joint_gap_px"]
        grA = ax["motion_A"]["arms"]["right"]["angles"]["-25"]["joint_gap_px"]
        grB = ax["motion_B"]["arms"]["right"]["angles"]["-25"]["joint_gap_px"]
        grC = ax["motion_C"]["arms"]["right"]["angles"]["-25"]["joint_gap_px"]
        ltA = rh["motion_A_split"]["thigh_motion_reveals"]["left"]["abduct_20"]["revealed_bg_with_patch_px"]
        ltB = rh["motion_B"]["thigh_motion_reveals"]["left"]["abduct_20"]["revealed_bg_with_patch_px"]
        ltC = rh["motion_C"]["thigh_motion_reveals"]["left"]["abduct_20"]["revealed_bg_with_patch_px"]
        print(
            f"  - {tid:10s}: Vai trái +25° hở A/B/C={glA}/{glB}/{glC} px | "
            f"Vai phải -25° hở A/B/C={grA}/{grB}/{grC} px | "
            f"Đùi trái +20° lộ nền sau đùi A_split/B/C={ltA}/{ltB}/{ltC} px"
        )
    if m["godot_front_verification"]:
        for bkey, gd in m["godot_front_verification"].items():
            print(
                f"  - Godot {bkey:7s}: ok={gd['all_checks_ok']} | "
                f"near {gd['total_near_before_px']} -> {gd['total_near_after_px']} "
                f"(closed {gd['total_near_closed_px']} px)"
            )
    print(f"[MV-05] Holdout chống rò GT (0 diff): {m['holdout_benchmark']['anti_leakage_verified_zero_diff']}")
    print(f"[MV-05] Bảo vệ {m['protected_integrity']['protected_file_count']} tệp nguồn & latest: {m['protected_integrity']['all_protected_files_unchanged']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
