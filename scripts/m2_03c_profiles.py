"""CLI entrypoint for M2-03C v1 · Universal Region Material & Deformation Profiles.

Runs both `preserve_approved` and `independent_blinded` modes across all verified
`part_graph.json` assets in the M2-03B source manifest, checks ID/order invariance,
verifies C01–C05 integrity gates, and writes all outputs strictly to a new isolated
`--out-dir` without modifying any prior runs, images, meshes, rigs, or Studio files.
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

from processing.part_profiles import (  # noqa: E402
    DEFAULT_BENCHMARK_DIR,
    DEFAULT_FIX5_INVENTORY,
    DEFAULT_FIX5_MANIFEST,
    M2_03C_VERSION,
    run_m2_03c_pipeline,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="M2-03C v1: Generate region material & deformation proposals (preserve_approved + independent_blinded)."
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="Target empty/new directory for isolated run outputs (refuses to overwrite non-empty directory).",
    )
    p.add_argument(
        "--source-manifest",
        type=Path,
        default=DEFAULT_FIX5_MANIFEST,
        help="Path to verified M2-03B manifest (default: fix5 run_1; intact copies at other paths are supported).",
    )
    p.add_argument(
        "--source-inventory",
        type=Path,
        default=None,
        help=(
            "Independent SHA-256 source inventory JSON used in default verified_inventory mode "
            f"(default: {DEFAULT_FIX5_INVENTORY}). Cannot be combined with --allow-custom-inputs."
        ),
    )
    p.add_argument(
        "--allow-custom-inputs",
        action="store_true",
        help=(
            "Explicitly run in custom_unverified mode for standalone custom/synthetic test graphs "
            "(skips fix5 inventory lock, still enforces schema/resource/invariance checks, never marks completed_verified)."
        ),
    )
    p.add_argument(
        "--benchmark-dir",
        type=Path,
        default=DEFAULT_BENCHMARK_DIR,
        help="Benchmark directory for read-only integrity snapshot (default: runs/auto/benchmark/geometry-e4597eea).",
    )
    p.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional locked JSON configuration file overriding default M2-03C thresholds.",
    )
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.allow_custom_inputs and args.source_inventory is not None:
        print(
            "[M2-03C ERROR] ValueError: Cannot combine --allow-custom-inputs with --source-inventory.",
            file=sys.stderr,
        )
        return 1

    input_mode = "custom_unverified" if args.allow_custom_inputs else "verified_inventory"
    inv_path = None if args.allow_custom_inputs else (args.source_inventory or DEFAULT_FIX5_INVENTORY)

    cfg = None
    if args.config is not None:
        try:
            cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[M2-03C ERROR] Failed to read config JSON {args.config}: {exc}", file=sys.stderr)
            return 1

    try:
        manifest = run_m2_03c_pipeline(
            args.out_dir,
            source_manifest_path=args.source_manifest,
            source_inventory_path=inv_path,
            input_mode=input_mode,
            benchmark_dir=args.benchmark_dir,
            config=cfg,
        )
    except Exception as exc:
        print(f"[M2-03C ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    tot = manifest["totals"]
    print(
        f"[M2-03C OK] {M2_03C_VERSION} | mode={manifest['input_mode']} | status={manifest['status']} | "
        f"graphs={tot['graphs']} parts={tot['parts']} regions={tot['regions']} | "
        f"motion_proposed={tot['motion_proposed']} (match={tot['motion_match_on_proposed']}/{tot['motion_proposed']}) | "
        f"auto={tot['auto']} review={tot['review']} | "
        f"c03_pipelines={manifest['c03_every_pipeline_has_motion']} "
        f"c03_inv={manifest['c03_all_invariance_passed']} "
        f"c04_ok={manifest['c04_all_matched']} "
        f"protected_ok={manifest['protected_integrity']['all_protected_files_unchanged']}"
    )
    print(f"Manifest: {Path(manifest['out_dir']) / 'm2_03c_manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
