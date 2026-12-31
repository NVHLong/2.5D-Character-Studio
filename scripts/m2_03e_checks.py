"""CLI entrypoint for M2-03E v1 · Godot Headless Motion Expansion (Arms, Legs & Hems).

Verifies all locked M2-03D & M2-03B fix5 sources BEFORE invoking Godot headless on an
isolated staged copy of `front_fix1`'s bundle across all 25 poses in `codex_sweep_poses.json`,
compares deformed coordinates against independent pure-Python forward kinematics + skinning,
runs offset (+3 px x at step 12) and frozen-at-rest probes, and writes all outputs to `--out-dir`.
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

from processing.motion_checks_e import (  # noqa: E402
    DEFAULT_BENCHMARK_DIR,
    DEFAULT_D_AUDIT_LOG,
    DEFAULT_D_MANIFEST,
    DEFAULT_FIX5_INVENTORY,
    DEFAULT_FIX5_MANIFEST,
    M2_03E_VERSION,
    run_m2_03e_pipeline,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="M2-03E v1: Run offline Godot headless motion checks on 12 new front_fix1 regions."
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="Target empty/new directory for isolated outputs (refuses to overwrite non-empty directory).",
    )
    p.add_argument(
        "--d-manifest",
        type=Path,
        default=DEFAULT_D_MANIFEST,
        help="Path to locked M2-03D run_1 manifest (intact copies at other paths are supported).",
    )
    p.add_argument(
        "--d-audit-log",
        type=Path,
        default=DEFAULT_D_AUDIT_LOG,
        help="Codex audit.log containing locked SHA-256 hashes for M2-03D data artifacts.",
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
        "--benchmark-dir",
        type=Path,
        default=DEFAULT_BENCHMARK_DIR,
        help="Benchmark directory for read-only integrity snapshot.",
    )
    p.add_argument(
        "--godot-exe",
        type=Path,
        default=None,
        help="Optional explicit path to Godot console executable.",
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
            print(f"[M2-03E ERROR] Failed to read config JSON {args.config}: {exc}", file=sys.stderr)
            return 1

    try:
        manifest = run_m2_03e_pipeline(
            args.out_dir,
            d_manifest_path=args.d_manifest,
            d_audit_log_path=args.d_audit_log,
            b_manifest_path=args.b_manifest,
            b_inventory_path=args.b_inventory,
            benchmark_dir=args.benchmark_dir,
            godot_exe=args.godot_exe,
            config=cfg,
        )
    except Exception as exc:
        print(f"[M2-03E ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    tot = manifest["totals"]
    dv = manifest["detector_verdicts"]
    print(
        f"[M2-03E OK] {M2_03E_VERSION} | status={manifest['status']} | "
        f"regions={tot['total_regions']} measured={tot['measured_regions']} "
        f"(pass={tot['pass']} fail={tot['fail']} review={tot['review']}) | "
        f"offset={dv['offset_detected']}/{dv['offset_rows']} "
        f"frozen={dv['frozen_eligible_detected']}/{dv['frozen_eligible']} "
        f"low_exc_review={dv['low_excitation_review']} "
        f"real_defects={len(manifest['real_rig_clean_defects'])} "
        f"protected_ok={manifest['protected_integrity']['all_protected_files_unchanged']}"
    )
    print(f"Manifest: {Path(manifest['out_dir']) / 'm2_03e_manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
