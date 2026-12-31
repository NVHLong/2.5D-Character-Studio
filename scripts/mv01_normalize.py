"""CLI entrypoint for MV-01 · Chuẩn hóa và căn chỉnh bốn góc cùng A-pose.

Example:
    python scripts/mv01_normalize.py --out-dir runs/mv-01/demo-001
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.multiview_align import run_mv01_pipeline

DEFAULT_APOSE = ROOT / "runs/front-flow-review-f3ac1f/front_apose.png"
DEFAULT_BUNDLE = ROOT / "runs/front-flow-review-f3ac1f/20261230-114743-front-4v-v001/four_views.json"
DEFAULT_SHEET = ROOT / "runs/front-flow-review-f3ac1f/front_turnaround_4views.png"
DEFAULT_REF_FRONT = ROOT / "fixtures/front.png"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="MV-01 · Chuẩn hóa và căn chỉnh 4 góc nhìn + A-pose trên CPU ngoại tuyến."
    )
    p.add_argument(
        "--out-dir",
        required=True,
        help="Thư mục xuất kết quả mới (từ chối ghi đè nếu đã tồn tại và không rỗng).",
    )
    p.add_argument(
        "--apose",
        default=str(DEFAULT_APOSE),
        help="Đường dẫn ảnh A-pose (mặc định: bản trong workspace).",
    )
    p.add_argument(
        "--bundle",
        default=str(DEFAULT_BUNDLE),
        help="Đường dẫn tệp four_views.json của bộ bốn góc Studio.",
    )
    p.add_argument(
        "--sheet",
        default=str(DEFAULT_SHEET),
        help="Đường dẫn bảng 2×2 nguồn để đối chiếu từng pixel (bỏ trống 'none' để bỏ qua).",
    )
    p.add_argument(
        "--ref-front",
        default=str(DEFAULT_REF_FRONT),
        help="Đường dẫn front gốc M1 dùng đối chiếu riêng (bỏ trống 'none' để bỏ qua).",
    )
    p.add_argument(
        "--landmarks-config",
        default=None,
        help="Tệp JSON cấu hình mốc thủ công tùy chọn (nếu có).",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    sheet_path = None if str(args.sheet).lower() == "none" else Path(args.sheet)
    ref_path = None if str(args.ref_front).lower() == "none" else Path(args.ref_front)
    lm_cfg = Path(args.landmarks_config) if args.landmarks_config else None

    manifest = run_mv01_pipeline(
        apose_path=Path(args.apose),
        bundle_json_path=Path(args.bundle),
        out_dir=Path(args.out_dir),
        sheet_path=sheet_path,
        ref_front_path=ref_path,
        landmarks_config_path=lm_cfg,
    )

    canvas = manifest["common_canvas"]
    print(f"[MV-01] Hoàn tất -> {Path(args.out_dir).resolve()}")
    print(
        f"[MV-01] Canvas chung: {canvas['width']}x{canvas['height']} | "
        f"top={canvas['target_top_y']:.1f}, foot={canvas['target_foot_y']:.1f}, "
        f"axis_x={canvas['target_center_x']:.1f}"
    )
    for vid, rec in manifest["views"].items():
        tf = rec["transform"]
        print(
            f"  - {vid:10s}: src={rec['dims'][0]}x{rec['dims'][1]} "
            f"scale={tf['scale']:.4f}x upscaled={tf['upscaled']} "
            f"roundtrip_err={tf['roundtrip_max_error_px']:.2e}px "
            f"clip={not rec['aligned_stats']['zero_clipping_verified']}"
        )
    print(
        f"[MV-01] Nguồn toàn vẹn trước/sau: {manifest['source_integrity']['all_sources_unchanged']} | "
        f"Cảnh báo: {len(manifest['warnings'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
