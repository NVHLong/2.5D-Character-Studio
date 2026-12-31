"""CLI entrypoint for MV-04 · Đối chiếu bộ phận giữa bốn góc nhìn.

Examples:
    python scripts/mv04_multiview_correspondence.py --out-dir runs/mv-04/20261230-mv04-final/audit
    python scripts/mv04_multiview_correspondence.py --out-dir runs/mv-04/20261230-mv04-final/audit --resume
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.mv04_correspondence import (
    DEFAULT_CHECKMARKS,
    DEFAULT_FRONT_FIXTURE,
    DEFAULT_FRONT_M1_META,
    DEFAULT_MV01_MANIFEST,
    DEFAULT_MV02_MANIFEST,
    run_mv04_pipeline,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="MV-04 · Đối chiếu bộ phận giữa 4 góc nhìn Flow trên CPU ngoại tuyến."
    )
    p.add_argument(
        "--out-dir",
        required=True,
        help="Thư mục xuất MV-04 mới (từ chối ghi đè nếu đã có dữ liệu trừ khi truyền --resume cho lượt dở dang).",
    )
    p.add_argument("--mv01-manifest", default=str(DEFAULT_MV01_MANIFEST))
    p.add_argument("--checkmarks", default=str(DEFAULT_CHECKMARKS))
    p.add_argument("--mv02-manifest", default=str(DEFAULT_MV02_MANIFEST))
    p.add_argument("--front-fixture", default=str(DEFAULT_FRONT_FIXTURE))
    p.add_argument("--front-m1-meta", default=str(DEFAULT_FRONT_M1_META))
    p.add_argument("--resume", action="store_true")
    return p


def _configure_utf8_stdio() -> None:
    """Ensure stdout/stderr never fail with charmap UnicodeEncodeError on Windows."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    args = build_parser().parse_args(argv)
    res = run_mv04_pipeline(
        out_dir=Path(args.out_dir),
        mv01_manifest_path=Path(args.mv01_manifest),
        checkmarks_path=Path(args.checkmarks),
        mv02_manifest_path=Path(args.mv02_manifest),
        front_fixture_path=Path(args.front_fixture),
        front_m1_meta_path=Path(args.front_m1_meta),
        resume=bool(args.resume),
    )
    mat = res["part_view_matrix"]
    print(f"[MV-04] Hoàn tất -> {Path(args.out_dir).resolve()}")
    print(
        f"[MV-04] Ma trận: {mat['part_count']} bộ phận x {mat['view_count']} góc = {mat['total_cells']} ô | "
        f"Phân bố hiển thị: {mat['counts_by_visibility']}"
    )
    for vid, va in res["cpu_prediction_audits"].items():
        sw = {m: va["models"][m]["side_swapped"] for m in ("mediapipe", "dwpose", "vitpose")}
        fb = {m: va["models"][m]["front_back_confused"] for m in ("mediapipe", "dwpose", "vitpose")}
        print(f"  - {vid:10s}: side_swapped={sw} | front_back_confused={fb} | seg_audit={va['segformer_side_audit']}")
    print(
        f"[MV-04] Nguồn, chuẩn & con trỏ latest không đổi: "
        f"{res['protected_integrity']['all_protected_files_unchanged']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
