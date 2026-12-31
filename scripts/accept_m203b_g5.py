"""Fixed G5 ownership regression. Runs the production CLI on disposable copies only."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "m2_03b_manifest.json"
MARKERS = ("godot_g4/review/note.txt", "godot_fix1_reg/poses_39/artist.txt",
           "godot_ref_margin/personal.txt")
PASSED = "completed_godot_verified"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def run_case(source, folder, legacy):
    shutil.copytree(source, folder)
    manifest = folder / MANIFEST
    files = [folder / name for name in MARKERS]
    errors, events = [], []
    for f in files:
        if f.exists():
            raise ValueError(f"Expected clean source, found {f}")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(("QA only " + f.name).encode())
    before = dict(zip(MARKERS, map(digest, files)))

    def invoke(flag):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "scripts/m2_03b_universal_parts.py",
             "--out-dir", str(folder), flag], cwd=ROOT, capture_output=True,
            encoding="utf-8", errors="replace", timeout=300)
        doc = read(manifest)
        after = dict(zip(MARKERS, map(digest, files)))
        owned = set(doc.get("managed_prepare_files", [])) | set(doc.get("managed_verify_files", []))
        events.append(dict(flag=flag, exit_code=result.returncode, status=doc.get("status"),
                           hashes=after, claimed=sorted(owned.intersection(MARKERS)),
                           stderr=result.stderr[-1200:]))
        if before != after:
            errors.append("P0 changed_or_missing_file " + flag)
        return result.returncode, doc

    if legacy:
        doc = read(manifest)
        doc["managed_verify_files"] = sorted(set(doc["managed_verify_files"]) | set(MARKERS))
        manifest.write_text(json.dumps(doc), encoding="utf-8")
    else:
        code, doc = invoke("--verify-godot-only")
        if code or doc.get("status") != PASSED:
            errors.append("P1 clean_verify_failed")
        if events[-1]["claimed"]:
            errors.append("P0 claimed_unmanaged_files")
    (folder / "bundle/meshes.json").write_text("{}", encoding="utf-8")
    code, doc = invoke("--resume")
    if doc.get("status") not in {"failed_validation", "prepared_awaiting_godot"} or doc.get("g4_evaluation"):
        errors.append("P1 stale_verdict")
    if code == 0 and (not read(folder / "bundle/meshes.json").get("meshes") or not doc.get("pending_steps")):
        errors.append("P1 invalid_rebuild")
    return dict(before=before, events=events, errors=errors)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, required=True, help="Clean verified M2-03B run")
    args = ap.parse_args()
    source = args.source.resolve(strict=True)
    if not source.is_relative_to((ROOT / "runs/m2-03b").resolve()):
        ap.error("Use a verified run under runs/m2-03b")
    doc = read(source / MANIFEST)
    if doc.get("status") != PASSED:
        ap.error("Source must be verified")
    for path in source.rglob("*"):
        if path.is_symlink() or path.is_junction():
            ap.error("Source must be a regular directory tree")
    for k in ("managed_prepare_files", "managed_verify_files"):
        for name in doc[k]:
            f = Path(name)
            if f.anchor or ".." in f.parts or ":" in name:
                ap.error("Unsafe inventory path")
    root = Path(tempfile.mkdtemp(prefix="qa-m203b-", dir=ROOT / "runs"))
    print(root, flush=True)
    report = dict(version=1, source=str(source), source_manifest=digest(source / MANIFEST),
                  cases={}, passed=False)
    for case in ("verify_then_resume", "legacy_inventory"):
        try:
            data = run_case(source, root / case, case == "legacy_inventory")
        except Exception as exc:
            data = {"errors": [f"P1 incomplete_case {exc!r}"]}
        report["cases"][case] = data
        print(case, data["errors"] or "PASS", flush=True)
        (root / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    report["passed"] = (all(not d["errors"] for d in report["cases"].values())
                        and report["source_manifest"] == digest(source / MANIFEST))
    (root / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
