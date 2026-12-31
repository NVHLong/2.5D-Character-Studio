"""Codex M2-03F v1. Verify measured vertex errors and GIF delivery."""
from pathlib import Path
import json
import math
import sys
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MESH = json.loads((ROOT / "runs/m2-03b/20261230-m2-03b-fix5/run_1/bundle/meshes.json").read_text("utf8"))["meshes"]
PARTS = ("left_thigh", "left_shin", "right_thigh", "right_shin", "hem_front", "rear_hem")
FAULTS = ("left_shin", "right_shin", "hem_front", "rear_hem")


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def distance(a, b):
    need(len(a) == len(b) > 0, "vertex count")
    for pt in a + b:
        need(len(pt) == 2 and all(type(x) in (int, float) and math.isfinite(x) for x in pt), "invalid xy")
    return max(math.dist(x, y) for x, y in zip(a, b))


def verify(doc, counts):
    clean = doc["clean"]
    need(set(clean) == set(PARTS), "clean parts")
    for part in PARTS:
        frames = clean[part]
        need(len(frames) == 48 and all(len(v) == counts[part] for v in frames), part)
        need(max(distance(frames[0], v) for v in frames) > 2, "insufficient motion " + part)
    for part in FAULTS:
        case = doc["probes"][part]
        results = []
        for stage in ("before", "after"):
            need(len(case[stage]) == 48, "probe frame count")
            errors = [distance(x, y) for x, y in zip(clean[part], case[stage])]
            results.append([max(errors[::2]), max(errors[1::2])])
        need(min(results[0]) > 2 and max(results[1]) <= 1, "repair " + part)
        print(part, results)


def self_test():
    clean = {part: [[[i % 8, 0]] for i in range(48)] for part in PARTS}
    probes = {p: dict(before=[[[0, 0]] for _ in range(48)], after=clean[p]) for p in FAULTS}
    doc = dict(clean=clean, probes=probes)
    counts = dict.fromkeys(PARTS, 1)
    verify(doc, counts)
    probes["left_shin"]["after"] = probes["left_shin"]["before"]
    try:
        verify(doc, counts)
    except ValueError as e:
        need(str(e) == "repair left_shin", "unexpected self-test error")
        print("CHECKER_ONLY. No product verdict.")
        return
    raise RuntimeError("missed unrepaired leg")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    else:
        root = Path(sys.argv[1])
        verify(json.loads((root / "comparison.json").read_text("utf8")),
               {p: MESH[p]["vertex_count"] for p in PARTS})
        for name in ("before", "after", "comparison"):
            with Image.open(root / (name + ".gif")) as gif:
                need(gif.format == "GIF" and gif.n_frames == 48, name)
                need(gif.info.get("loop") == 0, "loop " + name)
                for i in range(48):
                    gif.seek(i)
                    gif.load()
                    need(gif.info.get("duration") == 100, "timing " + name)
        print("F evidence OK. Review Godot provenance, patch scope and visuals separately.")
