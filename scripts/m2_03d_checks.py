"""CLI entrypoint for M2-03D v1 · Automated Regional Motion & Deformation Checks.

Verifies all locked M2-03C fix1 & M2-03B fix5 sources (manifests, profiles, 9 graphs,
internal resource hashes, and both saved Godot 25-step traces) BEFORE analysis, evaluates
phase-aware regional motion constraints, runs in-memory fault injection probes & D04
synthetic sweeps, and writes all deterministic outputs to a new isolated `--out-dir`.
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

from processing.motion_checks import (  # noqa: E402
    DEFAULT_BENCHMARK_DIR,
    DEFAULT_C_MANIFEST,
    DEFAULT_C_SUMMARY_LOG,
    DEFAULT_FIX5_INVENTORY,
    DEFAULT_FIX5_MANIFEST,
    M2_03D_VERSION,
    run_m2_03d_pipeline,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="M2-03D v1: Run automated phase-aware regional motion checks on locked M2-03C & M2-03B outputs."
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="Target empty/new directory for isolated run outputs (refuses to overwrite non-empty directory).",
    )
    p.add_argument(
        "--c-manifest",
        type=Path,
        default=DEFAULT_C_MANIFEST,
        help="Path to locked M2-03C fix1 manifest (intact copies at other paths are supported).",
    )
    p.add_argument(
        "--b-manifest",
        type=Path,
        default=DEFAULT_FIX5_MANIFEST,
        help="Path to locked M2-03B fix5 manifest (intact copies at other paths are supported).",
    )
    p.add_argument(
        "--b-inventory",
        type=Path,
        default=DEFAULT_FIX5_INVENTORY,
        help="Independent SHA-256 inventory JSON for M2-03B fix5 graphs.",
    )
    p.add_argument(
        "--c-summary-log",
        type=Path,
        default=DEFAULT_C_SUMMARY_LOG,
        help="Independent Codex summary.log containing locked SHA-256 hashes for M2-03C artifacts and Godot traces.",
    )
    p.add_argument(
        "--benchmark-dir",
        type=Path,
        default=DEFAULT_BENCHMARK_DIR,
        help="Benchmark directory for read-only integrity snapshot.",
    )
    p.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional locked JSON configuration file.",
    )
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    cfg = None
    if args.config is not None:
        try:
            cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[M2-03D ERROR] Failed to read config JSON {args.config}: {exc}", file=sys.stderr)
            return 1

    try:
        manifest = run_m2_03d_pipeline(
            args.out_dir,
            c_manifest_path=args.c_manifest,
            b_manifest_path=args.b_manifest,
            b_inventory_path=args.b_inventory,
            c_summary_log_path=args.c_summary_log,
            benchmark_dir=args.benchmark_dir,
            config=cfg,
        )
    except Exception as exc:
        print(f"[M2-03D ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    tot = manifest["totals"]
    sv = manifest["sample_verdicts"]
    print(
        f"[M2-03D OK] {M2_03D_VERSION} | status={manifest['status']} | "
        f"graphs={tot['graphs']} regions={tot['total_regions']} "
        f"measured={tot['measured_regions']} (pass={tot['pass']} fail={tot['fail']}) review={tot['review']} | "
        f"weighted={sv['three_phase_weighted']} rigid_neg={sv['three_phase_rigid_negative']} "
        f"probes_ok={sv['d03_fault_probes_all_localized']} d04_ok={sv['d04_synthetic_3_clean_3_faulty_ok']} "
        f"protected_ok={manifest['protected_integrity']['all_protected_files_unchanged']}"
    )
    print(f"Manifest: {Path(manifest['out_dir']) / 'm2_03d_manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
