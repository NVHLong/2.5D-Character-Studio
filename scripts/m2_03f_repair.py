"""CLI entrypoint for M2-03F v1 · Automated Local Weight & Anchor Repair + Visual GIF Comparison.

Verifies locked M2-03E, M2-03D, and M2-03B fix5 sources BEFORE execution, runs Godot headless
across the 48-frame leg & hem sweep, executes 4 controlled fault probes + blinded even-step
local repair + odd-step verification + harmful-candidate rejection proof + E-25 regression,
and renders `before.gif`, `after.gif`, `comparison.gif` + 4 close-up PNGs into `--out-dir`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.motion_repair_f import (  # noqa: E402
    DEFAULT_BENCHMARK_DIR,
    DEFAULT_D_AUDIT_LOG,
    DEFAULT_D_MANIFEST,
    DEFAULT_E_AUDIT_LOG,
    DEFAULT_E_MANIFEST,
    DEFAULT_FIX5_INVENTORY,
    DEFAULT_FIX5_MANIFEST,
    M2_03F_VERSION,
    run_m2_03f_pipeline,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="M2-03F v1: Run 48-frame Godot leg/hem sweep, blinded local repair, and visual GIF export."
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="Target empty/new directory for isolated run outputs (refuses to overwrite non-empty directory).",
    )
    p.add_argument("--e-manifest", type=Path, default=DEFAULT_E_MANIFEST)
    p.add_argument("--e-audit-log", type=Path, default=DEFAULT_E_AUDIT_LOG)
    p.add_argument("--d-manifest", type=Path, default=DEFAULT_D_MANIFEST)
    p.add_argument("--d-audit-log", type=Path, default=DEFAULT_D_AUDIT_LOG)
    p.add_argument("--b-manifest", type=Path, default=DEFAULT_FIX5_MANIFEST)
    p.add_argument("--b-inventory", type=Path, default=DEFAULT_FIX5_INVENTORY)
    p.add_argument("--benchmark-dir", type=Path, default=DEFAULT_BENCHMARK_DIR)
    p.add_argument("--godot-exe", type=Path, default=None)
    p.add_argument("--config", type=Path, default=None)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    cfg = None
    if args.config is not None:
        try:
            cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[M2-03F ERROR] Failed to read config JSON {args.config}: {exc}", file=sys.stderr)
            return 1

    try:
        manifest = run_m2_03f_pipeline(
            args.out_dir,
            e_manifest_path=args.e_manifest,
            e_audit_log_path=args.e_audit_log,
            d_manifest_path=args.d_manifest,
            d_audit_log_path=args.d_audit_log,
            b_manifest_path=args.b_manifest,
            b_inventory_path=args.b_inventory,
            benchmark_dir=args.benchmark_dir,
            godot_exe=args.godot_exe,
            config=cfg,
        )
    except Exception as exc:
        print(f"[M2-03F ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print(
        f"[M2-03F OK] {M2_03F_VERSION} | status={manifest['status']} | "
        f"f02_ok={manifest['f02_all_ok']} clean_real_defects={manifest['real_rig_defects_detected']} | "
        f"f03_f04_ok={manifest['f03_f04_all_ok']} "
        f"harmful_rejected={manifest['f04_harmful_candidate_proof']['auto_rejected']} "
        f"e25_reg={manifest['f06_e25_regression']['passed']} "
        f"protected_ok={manifest['protected_integrity']['all_protected_files_unchanged']}"
    )
    print(f"Manifest: {Path(manifest['out_dir']) / 'm2_03f_manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
