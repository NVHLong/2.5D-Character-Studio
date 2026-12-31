"""WOLF-01 · Wolf Lab CLI & Studio Worker (W01 -> W03 + verification).

Usage:
    # Full pipeline with checkpoint/resume support:
    python -B scripts/wolf_lab.py --sheet runs/wolf-lab/source/sheet.png --out-dir runs/wolf-lab/v1 [--resume]

    # Positional Studio worker mode (called by godot/studio/surface_preview.gd):
    python -B scripts/wolf_lab.py <sheet_path> <out_dir>
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.wolf_w01 import EXPECTED_WOLF_SHEET_SHA256, run_w01_extract, sha256_file
from processing.wolf_w02 import run_w02_layers_and_patches
from processing.wolf_w03 import FPS, WORK_SCALE, run_w03_rig_and_animate

WOLF_LAB_VERSION = "wolf_01_v1.0.0"


def run_wolf_lab_pipeline(
    sheet_path: Path,
    out_dir: Path,
    *,
    resume: bool = False,
    verify_expected_sha: bool = False,
    extract_b: bool = False,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    sheet_path = Path(sheet_path).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines = [f"[{dt.datetime.now(dt.timezone.utc).isoformat()}] Wolf Lab {WOLF_LAB_VERSION} start | sheet={sheet_path.name} resume={resume}"]

    cfg = {
        "version": WOLF_LAB_VERSION,
        "source_sheet_sha256": sha256_file(sheet_path),
        "extract_b": extract_b,
        "work_scale": WORK_SCALE,
        "fps": FPS,
        "clips": {"idle": 60, "wave": 60, "combined": 110},
        "mode": "cpu_offline",
    }
    (out_dir / "config.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---- W01 ----
    w01_dir = out_dir / "w01"
    w01_meta_p = w01_dir / "w01_metadata.json"
    if resume and w01_meta_p.is_file() and (w01_dir / "A_rgba.png").is_file():
        w01_meta = json.loads(w01_meta_p.read_text(encoding="utf-8"))
        if w01_meta.get("source_sheet_sha256") == cfg["source_sheet_sha256"]:
            log_lines.append("W01: resumed from verified checkpoint.")
        else:
            w01_meta = run_w01_extract(
                sheet_path, w01_dir, extract_b=extract_b,
                expected_sha256=EXPECTED_WOLF_SHEET_SHA256 if verify_expected_sha else None,
            )
            log_lines.append("W01: re-extracted (source SHA changed).")
    else:
        w01_meta = run_w01_extract(
            sheet_path, w01_dir, extract_b=extract_b,
            expected_sha256=EXPECTED_WOLF_SHEET_SHA256 if verify_expected_sha else None,
        )
        log_lines.append(f"W01: extracted A {w01_meta['figures']['A']['native_size_wh']} (B={w01_meta['B_status']}).")

    # ---- W02 (A) ----
    a_dir = out_dir / "A"
    w02_meta_p = a_dir / "w02_manifest.json"
    if resume and w02_meta_p.is_file() and (a_dir / "layers_visible_board.png").is_file():
        w02_meta = json.loads(w02_meta_p.read_text(encoding="utf-8"))
        if w02_meta.get("coverage_verification", {}).get("exact_100pct_match"):
            log_lines.append("W02(A): resumed from verified checkpoint.")
        else:
            w02_meta = run_w02_layers_and_patches(w01_dir / "A_rgba.png", w01_meta["figures"]["A"], a_dir)
            log_lines.append("W02(A): re-ran layers & patches.")
    else:
        w02_meta = run_w02_layers_and_patches(w01_dir / "A_rgba.png", w01_meta["figures"]["A"], a_dir)
        log_lines.append(
            f"W02(A): auto_v0={w02_meta['auto_v0_layer_count']} -> refined={w02_meta['visible_layer_count']} "
            f"patches={w02_meta['patch_count']} coverage_exact={w02_meta['coverage_verification']['exact_100pct_match']}"
        )

    # ---- W03 (A) ----
    rig_p = a_dir / "rig.json"
    if resume and rig_p.is_file() and (a_dir / "gifs/A_combined.gif").is_file():
        rig_doc = json.loads(rig_p.read_text(encoding="utf-8"))
        w03_meta = {
            "stage": "W03",
            "skeleton_bone_count": len(rig_doc.get("skeleton_bones", [])),
            "visible_layer_count": len(rig_doc.get("bones", [])),
            "soft_mesh_count": len(rig_doc.get("soft_meshes", {})),
            "metrics": rig_doc.get("metrics", {}),
            "gifs": rig_doc.get("gifs", {}),
        }
        log_lines.append("W03(A): resumed from verified checkpoint.")
    else:
        w03_meta = run_w03_rig_and_animate(a_dir, w02_meta)
        log_lines.append(
            f"W03(A): bones={w03_meta['skeleton_bone_count']} soft_meshes={w03_meta['soft_mesh_count']} "
            f"idle/wave/comb=60/60/110f @ 20fps heel_slip={w03_meta['metrics']['combined']['max_heel_slip_px']}px "
            f"flipped={w03_meta['metrics']['combined']['flipped_triangles_total']}"
        )

    # Write top-level Studio manifest (`wolf_manifest.json`) so Studio Wolf Lab knows available characters (A only vs A+B)
    wolf_manifest = {
        "profile": "wolf_lab",
        "version": WOLF_LAB_VERSION,
        "source_sheet_sha256": cfg["source_sheet_sha256"],
        "default_character": "A",
        "characters": {
            "A": {
                "label_vi": "A · Khăn đỏ",
                "label_en": "A · Red Scarf",
                "dir": "A",
                "rig_json": "A/rig.json",
                "status": "completed",
            }
        },
        "B_status": "chưa thử",
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "w01": {
            "native_size_wh": w01_meta["figures"]["A"]["native_size_wh"],
            "gap_between_figures": w01_meta["gap_between_figures"],
            "detached_marks_excluded": w01_meta["detached_marks_excluded"],
        },
        "w02": {
            "auto_v0_layer_count": w02_meta["auto_v0_layer_count"],
            "visible_layer_count": w02_meta["visible_layer_count"],
            "patch_count": w02_meta["patch_count"],
            "coverage_verification": w02_meta["coverage_verification"],
        },
        "w03": w03_meta,
    }
    (out_dir / "wolf_manifest.json").write_text(json.dumps(wolf_manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "wolf_lab.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    return wolf_manifest


def main() -> int:
    # Support both positional Studio worker invocation (`wolf_lab.py sheet out_dir [unused]`)
    # and explicit CLI flags (`--sheet ... --out-dir ... --resume`).
    if len(sys.argv) >= 3 and not sys.argv[1].startswith("-"):
        sheet_p = Path(sys.argv[1])
        out_p = Path(sys.argv[2])
        try:
            run_wolf_lab_pipeline(sheet_p, out_p, resume=False, verify_expected_sha=False)
            return 0
        except Exception as exc:
            out_p.mkdir(parents=True, exist_ok=True)
            (out_p / "error.txt").write_text(f"wolf_error: {exc}", encoding="utf-8")
            print(f"WOLF_LAB_ERROR: {exc}", file=sys.stderr)
            return 1

    ap = argparse.ArgumentParser(description="WOLF-01 Wolf Lab Pipeline (W01 -> W03)")
    ap.add_argument("--sheet", type=Path, default=ROOT / "runs/wolf-lab/source/sheet.png")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "runs/wolf-lab/v1")
    ap.add_argument("--resume", action="store_true", help="Resume from valid existing checkpoints.")
    ap.add_argument("--verify-sha", action="store_true", help="Verify official WOLF-01 sheet SHA-256.")
    args = ap.parse_args()

    res = run_wolf_lab_pipeline(args.sheet, args.out_dir, resume=args.resume, verify_expected_sha=args.verify_sha)
    print(
        f"WOLF_LAB_OK | {res['version']} | A layers={res['w02']['visible_layer_count']} "
        f"patches={res['w02']['patch_count']} bones={res['w03']['skeleton_bone_count']} "
        f"B={res['B_status']} elapsed={res['elapsed_sec']}s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
