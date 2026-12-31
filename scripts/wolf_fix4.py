"""CLI entry point for WOLF-01 FIX4 (pocket & shoulder gate + full 230-frame render)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.wolf_fix4 import run_fix4_full, run_fix4_gate


def main() -> int:
    parser = argparse.ArgumentParser(description="WOLF-01 FIX4 builder (intact pockets & clean under-arm)")
    parser.add_argument("--sheet", type=Path, default=ROOT / "runs" / "wolf-lab" / "source" / "sheet.png")
    parser.add_argument("--c-frames", type=Path, default=ROOT / "runs" / "asf-wolf" / "v3" / "sprites" / "frames")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "runs" / "wolf-lab" / "fix4")
    parser.add_argument("--fix2-dir", type=Path, default=ROOT / "runs" / "wolf-lab" / "fix2")
    parser.add_argument("--mode", choices=("gate", "full"), default="gate")
    args = parser.parse_args()

    if args.mode == "gate":
        rep = run_fix4_gate(args.sheet, args.c_frames, args.out_dir, args.fix2_dir)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0

    res = run_fix4_full(args.sheet, args.c_frames, args.out_dir)
    print(json.dumps(res["metrics"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
