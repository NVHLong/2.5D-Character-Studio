"""CLI entrypoint for MV-03 · So sánh A-pose với front gốc (độ phân giải gốc + đối chứng cùng chiều cao).

Examples:
    python scripts/mv03_compare_apose_front.py --out-dir runs/mv-03/20261230-mv03-final
    python scripts/mv03_compare_apose_front.py --out-dir runs/mv-03/20261230-mv03-final --resume
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.mv03_compare import (
    DEFAULT_CHECKMARKS,
    DEFAULT_FRONT_FIXTURE,
    DEFAULT_FRONT_GEOM,
    DEFAULT_FRONT_M1_META,
    DEFAULT_FRONT_TRIAL,
    DEFAULT_MV02_MANIFEST,
    run_mv03_pipeline,
)
from scripts.scan import STEPS as M05_STEPS


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="MV-03 · So sánh A-pose với front gốc (sản phẩm gốc & đối chứng cùng chiều cao)."
    )
    p.add_argument(
        "--out-dir",
        required=True,
        help="Thư mục xuất MV-03 mới (từ chối ghi đè nếu đã có dữ liệu trừ khi truyền --resume cho lượt dở dang).",
    )
    p.add_argument("--mv02-manifest", default=str(DEFAULT_MV02_MANIFEST))
    p.add_argument("--front-fixture", default=str(DEFAULT_FRONT_FIXTURE))
    p.add_argument("--front-m1-meta", default=str(DEFAULT_FRONT_M1_META))
    p.add_argument("--front-trial", default=str(DEFAULT_FRONT_TRIAL))
    p.add_argument("--front-geom", default=str(DEFAULT_FRONT_GEOM))
    p.add_argument("--checkmarks", default=str(DEFAULT_CHECKMARKS))
    p.add_argument("--resume", action="store_true")
    p.add_argument("--stop-after", choices=[s[0] for s in M05_STEPS], default=None)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    res = run_mv03_pipeline(
        out_dir=Path(args.out_dir),
        mv02_manifest_path=Path(args.mv02_manifest),
        front_fixture_path=Path(args.front_fixture),
        front_m1_meta_path=Path(args.front_m1_meta),
        front_trial_path=Path(args.front_trial),
        front_geom_path=Path(args.front_geom),
        checkmarks_path=Path(args.checkmarks),
        resume=bool(args.resume),
        stop_after=args.stop_after,
    )
    if res.get("status") == "paused":
        print(f"[MV-03] Tạm dừng ở giai đoạn {res['stage']} -> {Path(args.out_dir).resolve()}")
        return 0

    print(f"[MV-03] Hoàn tất -> {Path(args.out_dir).resolve()}")
    for cid in ("native_front", "native_apose", "ctrl_front", "ctrl_apose"):
        cm = res["metrics"][cid]
        print(
            f"  - {cid:13s}: dims={cm['dims'][0]}x{cm['dims'][1]} span_y={cm['char_span_y_px']:.1f} "
            f"layers={cm['exported_layer_count']} res={cm['residual_and_unresolved']['residual_gt0_px']}px "
            f"({cm['residual_and_unresolved']['residual_gt0_pct_of_fg']}%) "
            f"stray_op={cm['stray_fragments']['total_stray_ge128_px']}px "
            f"cycles={cm['occlusion']['cyclic_pairs']}"
        )
    print(
        f"[MV-03] Nguồn, chuẩn & con trỏ latest không đổi: "
        f"{res['protected_integrity']['all_protected_files_unchanged']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
