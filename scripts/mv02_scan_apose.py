"""CLI entrypoint for MV-02 · Quét và tách lớp A-pose cô lập trên CPU ngoại tuyến.

Examples:
    python scripts/mv02_scan_apose.py --out-dir runs/mv-02/20261230-mv02-v001
    python scripts/mv02_scan_apose.py --out-dir runs/mv-02/20261230-mv02-v001 --resume
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.mv02_apose_scan import EXPECTED_APOSE_SHA256, run_mv02_pipeline
from scripts.scan import STEPS as M05_STEPS

DEFAULT_MV01_MANIFEST = ROOT / "runs/mv-01/20261230-mv01-final/run_1/mv01_manifest.json"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="MV-02 · Quét M0.5 và tách lớp A-pose cô lập trên CPU ngoại tuyến."
    )
    p.add_argument(
        "--out-dir",
        required=True,
        help="Thư mục đầu ra MV-02 mới (từ chối ghi đè trừ khi truyền --resume cho lượt dở dang).",
    )
    p.add_argument(
        "--mv01-manifest",
        default=str(DEFAULT_MV01_MANIFEST),
        help="Đường dẫn mv01_manifest.json đã nghiệm thu.",
    )
    p.add_argument(
        "--apose",
        default=None,
        help="Tùy chọn ghi đè đường dẫn normalized/apose.png (vẫn kiểm tra SHA-256 và kích thước).",
    )
    p.add_argument(
        "--expected-sha256",
        default=EXPECTED_APOSE_SHA256,
        help="Mã SHA-256 bắt buộc của normalized/apose.png (truyền 'none' để chỉ đối chiếu manifest).",
    )
    p.add_argument(
        "--resume",
        action="store_true",
        help="Tiếp tục lượt chạy MV-02 bị gián đoạn trước đó trong --out-dir.",
    )
    p.add_argument(
        "--stop-after",
        choices=[s[0] for s in M05_STEPS],
        default=None,
        help="Tùy chọn tạm dừng sau một bước M0.5 cụ thể để kiểm tra checkpoint/resume.",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    exp_sha = None if str(args.expected_sha256).lower() == "none" else str(args.expected_sha256)
    apose_ov = Path(args.apose) if args.apose else None

    result = run_mv02_pipeline(
        mv01_manifest_path=Path(args.mv01_manifest),
        out_dir=Path(args.out_dir),
        apose_override_path=apose_ov,
        expected_sha256=exp_sha,
        resume=bool(args.resume),
        stop_after=args.stop_after,
    )

    if result.get("status") == "paused":
        print(f"[MV-02] Tạm dừng sau bước {result['paused_after']} -> {Path(args.out_dir).resolve()}")
        return 0

    m18 = result["m1_front_18_comparison"]
    pa = result["pixel_accounting"]
    pipe = result["pipeline"]
    print(f"[MV-02] Hoàn tất -> {Path(args.out_dir).resolve()}")
    print(
        f"[MV-02] Thời gian: {pipe['total_seconds']:.2f}s | "
        f"Đỉnh RAM bước cao nhất: {pipe['max_step_peak_rss_mb']} MB"
    )
    print(
        f"[MV-02] Lớp xuất: {m18['exported_named_layers_count']} "
        f"(khớp {len(m18['present_expected'])}/18 lớp M1 front | "
        f"thiếu: {m18['missing_expected']} | thêm: {m18['extra_layers']})"
    )
    print(
        f"[MV-02] Toàn vẹn ghép: {pa['reassembly_integrity_ok']} | "
        f"sai khác trước/sau cộng phần dư: "
        f"{pa['before_residual_vs_fg']['differing_rgba_pixels']} -> "
        f"{pa['after_residual_vs_fg']['differing_rgba_pixels']} px | "
        f"phần dư: {pa['residual_visible_px']} px (đục: {pa['residual_opaque_px']} px) | "
        f"chưa phân định: {pa['pending_unresolved_px']} px"
    )
    print(
        f"[MV-02] Dữ liệu chuẩn & con trỏ latest không đổi: "
        f"{result['protected_integrity']['all_protected_files_unchanged']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
