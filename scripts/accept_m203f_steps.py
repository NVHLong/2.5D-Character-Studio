"""F01 v1. Replace held-out frame 7 with frame 6 in a temporary Godot result."""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from processing import motion_repair_f as product

work = Path(tempfile.mkdtemp(prefix="qa-f01-", dir=root / "runs"))
original = product._read_json
reads = []
print(work, flush=True)


def inject(path, *args, **kwargs):
    p = Path(path)
    if p.name == "trace_48.json":
        reads.append(p.name)
        if len(reads) == 2:
            data = json.loads(p.read_text(encoding="utf8"))
            frames = data["frames"]
            assert [f["step"] for f in frames] == list(range(48))
            print("left_shin before: replacing step 7 with step 6", flush=True)
            frames[7] = frames[6]
            alternate = work / "duplicate.json"
            alternate.write_text(json.dumps(data), encoding="utf8")
            return original(alternate, *args, **kwargs)
    return original(path, *args, **kwargs)


with patch.object(product, "_read_json", inject):
    try:
        result = product.run_m2_03f_pipeline(work / "run")
    except (ValueError, RuntimeError) as exc:
        print("REJECTED", exc)
        if len(reads) != 2 or not any(w in str(exc).lower() for w in ("duplicate", "step", "frame", "pose")):
            raise
        sys.exit(0)
    print("reads", len(reads), "status", result["status"])
    sys.exit(1)

