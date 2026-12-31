"""Frozen v1 profile contract for Anti. Expected answers stay outside the classifier."""
from pathlib import Path
import argparse
import copy
import importlib
import json
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# pipeline, evidence, expected material, expected motion, expected review state
CASES = {
    "cuff": ("character", ["leather_grain", "flex_joint"], "leather", "weighted", "auto"),
    "sole": ("character", ["leather_grain", "rigid_span", "ground_contact"], "leather", "rigid", "auto"),
    "plate": ("character", ["metal_surface", "rigid_span"], "metal", "rigid", "auto"),
    "cape": ("character", ["woven_folds", "free_panel"], "fabric", "cloth", "auto"),
    "tail": ("creature", ["fur_surface", "serial_anchors"], "fur", "chain", "auto"),
    "wing": ("creature", ["thin_sheet", "boundary_anchors"], "membrane", "membrane", "auto"),
    "lid": ("object", ["wood_grain", "hinge"], "wood", "rigid", "auto"),
    "blade": ("object", ["metal_surface", "rigid_span"], "metal", "rigid", "auto"),
    "terrain": ("environment", ["soil_surface", "fixed_base"], "terrain", "static", "auto"),
    "trunk": ("environment", ["wood_grain", "fixed_base"], "wood", "static", "auto"),
    "empty": ("object", [], "unknown", "unknown", "review"),
    "weak": ("character", ["leather_grain"], "leather", "unknown", "review"),
    "contact_only": ("creature", ["ground_contact"], "unknown", "unknown", "review"),
    "conflict": ("environment", ["wood_grain", "metal_surface", "fixed_base"], "unknown", "static", "review"),
    "ambiguous": ("character", ["woven_folds", "rigid_span", "free_panel"], "fabric", "unknown", "review"),
}


def check(classifier):
    failures = {}
    for name, (pipeline, facts, material, motion, state) in CASES.items():
        try:
            outputs = []
            for evidence in (facts, list(reversed(facts))):
                data = dict(pipeline=pipeline, evidence=list(evidence))
                original = copy.deepcopy(data)
                result = classifier(data)
                if data != original:
                    raise ValueError("input modified")
                if tuple(result[k] for k in ("material", "motion", "state")) != (material, motion, state):
                    raise ValueError("wrong profile or review state")
                if not isinstance(result["reason"], str) or not result["reason"].strip():
                    raise ValueError("missing explanation")
                if not isinstance(result["used"], list) or set(result["used"]) != set(facts):
                    raise ValueError("missing or invented evidence")
                outputs.append((material, motion, state, sorted(result["used"]), result["reason"]))
            if outputs[0] != outputs[1]:
                raise ValueError("evidence order changed decision or reason")
        except Exception as exc:
            failures[name] = repr(exc)
    return failures


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true", help="Test the checker only")
    args = ap.parse_args()
    if args.self_test:
        keys = {(p, tuple(sorted(e))) for p,e,*_ in CASES.values()}
        if len(keys) != len(CASES) or len(check(lambda _: {})) != len(CASES):
            return 1
        def fixture(data):
            for p, e, m, mode, state in CASES.values():
                if p == data["pipeline"] and sorted(e) == sorted(data["evidence"]):
                    return dict(material=m, motion=mode, state=state, used=e, reason="fixture")
        if check(fixture):
            return 1
        print("CHECKER_ONLY", len(CASES), "cases. No product verdict.")
        return 0
    sys.path.insert(0, str(ROOT))
    try:
        classifier = importlib.import_module("processing.part_profiles").classify_region
    except (ImportError, AttributeError) as exc:
        print("BLOCKED", exc)
        return 2
    errors = check(classifier)
    report = dict(version=1, scope="profile_rules_only", cases=list(CASES), errors=errors)
    folder = Path(tempfile.mkdtemp(prefix="qa-m203c-", dir=ROOT / "runs"))
    (folder / "rules.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(folder, len(errors), "failures")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
