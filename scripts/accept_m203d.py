"""Codex D02 v1. Independent checks for regional motion limits."""
import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CASES = [
    ("character", "stance_load", "sole_slip", 1.5, "pass"),
    ("character", "stance_load", "sole_slip", 1.51, "fail"),
    ("character", "heel_lift", "sole_slip", 6, "not_applicable"),
    ("character", "heel_lift", "toe_slip", 1.51, "fail"),
    ("character", "heel_lift", "heel_rise", 3, "pass"),
    ("character", "heel_lift", "heel_rise", 2.99, "fail"),
    ("character", "stance_load", "cuff_error", 2.01, "fail"),
    ("character", "stance_load", "cuff_error", 2, "pass"),
    ("character", "stance_load", "cuff_flex", 4, "pass"),
    ("character", "stance_load", "cuff_flex", 0, "fail"),
    ("creature", "sweep", "anchor_error", 2, "pass"),
    ("creature", "sweep", "anchor_error", 2.1, "fail"),
    ("object", "sweep", "pivot_error", 1.5, "pass"),
    ("object", "sweep", "pivot_error", 2, "fail"),
    ("environment", "sweep", "base_drift", 0.05, "pass"),
    ("environment", "sweep", "base_drift", 0.051, "fail"),
    ("character", "stance_load", "cuff_error", None, "review"),
    ("object", "sweep", "pivot_error", None, "review"),
]


def main():
    assert len(set(CASES)) == len(CASES) == 18
    assert {r[-1] for r in CASES} == {"pass", "fail", "not_applicable", "review"}
    if sys.argv[1:] == ["--self-test"]:
        print("CHECKER_ONLY 18 cases. No product verdict.")
        return 0
    from processing.motion_checks import evaluate_metric
    failures = 0
    for i, (pipeline, phase, metric, value, status) in enumerate(CASES, 1):
        data = dict(pipeline=pipeline, phase=phase, metric=metric, value_px=value)
        original = copy.deepcopy(data)
        result = evaluate_metric(data)
        if (data != original or not isinstance(result, dict)
                or result.get("status") != status
                or not isinstance(result.get("reason"), str)
                or not result["reason"].strip()
                or result != evaluate_metric(dict(reversed(list(original.items()))))):
            failures += 1
            print(i, original, status, result)
    print(f"D02 {len(CASES)-failures}/{len(CASES)}")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
