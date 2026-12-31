"""CLI entry point for WOLF-01 FIX3 (ear & seam gate checks + full 230-frame render)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.wolf_fix3 import run_fix3_ear_and_gate_checks, run_fix3_full


def main() -> int:
    parser = argparse.ArgumentParser(description="WOLF-01 FIX3 builder (soft-mesh ears & sealed seams)")
    parser.add_argument("--sheet", type=Path, default=ROOT / "runs" / "wolf-lab" / "source" / "sheet.png")
    parser.add_argument("--c-frames", type=Path, default=ROOT / "runs" / "asf-wolf" / "v3" / "sprites" / "frames")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "runs" / "wolf-lab" / "fix3")
    parser.add_argument("--mode", choices=("gate", "full"), default="gate")
    args = parser.parse_args()

    if args.mode == "gate":
        rep = run_fix3_ear_and_gate_checks(args.sheet, args.c_frames, args.out_dir)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0

    res = run_fix3_full(args.sheet, args.c_frames, args.out_dir)
    print(json.dumps(res["metrics"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
