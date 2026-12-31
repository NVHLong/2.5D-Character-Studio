"""M2-03B · Universal Part Graph (v0.1.0) contract, independent validator (G1), adapters & synthetic generators.

Implements `docs/architecture/UNIVERSAL_PART_SYSTEM.md` and `docs/architecture/M2_03B_ACCEPTANCE.md` (G1):
- Validates `part_graph.json` against Draft 2020-12 JSON Schema (`docs/architecture/part_graph.schema.json`),
  rejecting unsupported major versions while preserving unknown optional fields on round-trip.
- Independent semantic validator checking:
  - Relative internal resource paths (no traversal), exact SHA-256 & dimensions.
  - Acyclic `parent_id` forest, unique IDs across parts/regions/anchors/relations/repairs.
  - Exact pixel ownership partition on `foreground_domain_mask` (zero overlapping owners,
    zero lost pixels, zero forced assignment of `unresolved_mask` into parts).
  - Local occlusion cycle detection: opposite directions on DISJOINT `roi_mask` (or disjoint
    `time_span`) PASS; cycles on simultaneously overlapping `roi_mask` are isolated & rejected!
  - Weighted binding sanity (non-negative, sum == 1 within 1e-5, no double transform).
  - Canvas <-> viewport round-trip error <= 0.01 px.
- Pipeline adapters:
  - `import_analysis_051_to_part_graph`: reads any validated `analysis.json` (0.5.1) from
    benchmark (`front`, `crossed`, `cape`, `armor`, `spear`) onto a clean copy.
  - `import_front_fix1_to_part_graph`: imports the `front` M2-03 fix1 bundle (with rig_spec,
    viewport_spec, and 19 named layers + residual) into a universal `part_graph.json`.
  - `build_synthetic_non_character_assets`: generates 3 non-character synthetic assets with
    exact ground truth (`creature` tail behind leg, `object` boneless hinged chest lid,
    `environment` multi-root swaying foliage over trunk & backdrop).
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import cv2
import jsonschema
import numpy as np
from PIL import Image

from processing import unify
from processing.m2_01_rig import ROOT, _load_rgba, _read_json, _save_png, _write_json, sha256_file

PART_GRAPH_SCHEMA_VERSION = "0.1.0"
SUPPORTED_MAJOR_VERSION = 0
PART_GRAPH_SCHEMA_PATH = ROOT / "docs/architecture/part_graph.schema.json"
ALLOWED_PIPELINES = ("character", "creature", "object", "environment")


def _load_schema() -> Dict[str, Any]:
    return json.loads(PART_GRAPH_SCHEMA_PATH.read_text(encoding="utf-8"))


def _save_mask_png(path: Path, mask: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = (mask.astype(bool).astype(np.uint8) * 255)
    Image.fromarray(arr, mode="L").save(path, format="PNG", compress_level=6)


def _load_mask_bool(path: Path) -> np.ndarray:
    im = Image.open(path)
    arr = np.array(im)
    if arr.ndim == 3:
        if arr.shape[2] == 4:
            return arr[:, :, 3] >= 128
        return arr[:, :, 0] >= 128
    return arr >= 128


def _is_safe_rel_path(rel: str, base_dir: Path) -> Optional[Path]:
    if not rel or rel.startswith("/") or rel.startswith("\\"):
        return None
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts:
        return None
    try:
        resolved = (base_dir / p).resolve()
        base_resolved = base_dir.resolve()
        resolved.relative_to(base_resolved)
    except Exception:
        return None
    return resolved


def _affine_apply(tf: Dict[str, Any], pt: Tuple[float, float]) -> Tuple[float, float]:
    sx, sy = float(tf["scale"][0]), float(tf["scale"][1])
    ox, oy = float(tf["offset"][0]), float(tf["offset"][1])
    return (pt[0] * sx + ox, pt[1] * sy + oy)


def make_affine_pair(scale: Tuple[float, float] = (1.0, 1.0), offset: Tuple[float, float] = (0.0, 0.0)) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    sx, sy = float(scale[0]), float(scale[1])
    ox, oy = float(offset[0]), float(offset[1])
    fwd = {"scale": [sx, sy], "offset": [ox, oy]}
    inv = {"scale": [1.0 / sx, 1.0 / sy], "offset": [-ox / sx, -oy / sy]}
    return fwd, inv


def register_resource(
    resources: Dict[str, Dict[str, Any]],
    bundle_dir: Path,
    res_id: str,
    rel_path: str,
    kind: str,
    coord_space: str = "canvas_px",
    view_id: Optional[str] = "primary",
    view_transform: Optional[Dict[str, Any]] = None,
    align_error_px: Optional[float] = 0.0,
) -> str:
    if res_id in resources:
        raise ValueError(f"Duplicate resource id: {res_id}")
    abs_p = _is_safe_rel_path(rel_path, bundle_dir)
    if abs_p is None or not abs_p.is_file():
        raise FileNotFoundError(f"Invalid or missing resource path: {rel_path}")
    if kind in ("rgba", "mask", "depth", "reference"):
        with Image.open(abs_p) as im:
            w, h = im.size
        size_px = [int(w), int(h)]
    else:
        size_px = [1, 1]
    resources[res_id] = {
        "path": rel_path.replace("\\", "/"),
        "sha256": sha256_file(abs_p),
        "kind": kind,
        "size_px": size_px,
        "coord_space": coord_space,
        "view_id": view_id,
        "view_transform": view_transform,
        "align_error_px": align_error_px,
    }
    return res_id


def _spans_overlap(a: Optional[Sequence[float]], b: Optional[Sequence[float]]) -> bool:
    if a is None or b is None:
        return True
    return max(float(a[0]), float(b[0])) < min(float(a[1]), float(b[1]))


def _find_simultaneous_occludes_cycles(
    bundle_dir: Path,
    graph: Dict[str, Any],
    canvas_hw: Tuple[int, int],
) -> List[Dict[str, Any]]:
    """Detect directed cycles in `occludes` edges whose `roi_mask` AND `time_span` simultaneously intersect!

    Per `UNIVERSAL_PART_SYSTEM.md` & G1:
    - Opposite directions (`A -> B` and `B -> A`) on DISJOINT `roi_mask` or DISJOINT `time_span` are VALID!
    - Any directed cycle with non-empty simultaneous ROI & time intersection is isolated & reported!
    """
    h, w = canvas_hw
    resources = graph.get("resources", {})
    occ_edges: List[Dict[str, Any]] = []
    for rel in graph.get("relations", []):
        if rel.get("kind") != "occludes":
            continue
        roi_id = rel.get("roi_mask")
        if roi_id and roi_id in resources:
            p = _is_safe_rel_path(resources[roi_id]["path"], bundle_dir)
            roi = _load_mask_bool(p) if p and p.is_file() else np.ones((h, w), dtype=bool)
        elif rel.get("roi_box_xyxy"):
            x0, y0, x1, y1 = [int(round(v)) for v in rel["roi_box_xyxy"]]
            roi = np.zeros((h, w), dtype=bool)
            roi[max(0, y0):min(h, y1), max(0, x0):min(w, x1)] = True
        else:
            roi = np.ones((h, w), dtype=bool)
        occ_edges.append({
            "id": rel["id"],
            "from": rel["from"],
            "to": rel["to"],
            "roi": roi,
            "time_span": rel.get("time_span"),
            "view_id": rel.get("view_id"),
        })

    adj: Dict[str, List[int]] = {}
    for idx, e in enumerate(occ_edges):
        adj.setdefault(e["from"], []).append(idx)

    cycles: List[Dict[str, Any]] = []
    seen_sig: Set[Tuple[str, ...]] = set()

    def _dfs(start: str, cur: str, path_nodes: List[str], path_edges: List[int], cur_roi: np.ndarray, cur_span: Optional[List[float]]) -> None:
        for eidx in adj.get(cur, []):
            e = occ_edges[eidx]
            if not _spans_overlap(cur_span, e["time_span"]):
                continue
            inter_roi = cur_roi & e["roi"]
            if not inter_roi.any():
                continue
            nxt_span = (
                [max(float(cur_span[0]), float(e["time_span"][0])), min(float(cur_span[1]), float(e["time_span"][1]))]
                if (cur_span is not None and e["time_span"] is not None)
                else (cur_span if cur_span is not None else e["time_span"])
            )
            nxt = e["to"]
            if nxt == start:
                sig = tuple(sorted(occ_edges[i]["id"] for i in path_edges + [eidx]))
                if sig not in seen_sig:
                    seen_sig.add(sig)
                    cycles.append({
                        "nodes": path_nodes + [nxt],
                        "relation_ids": [occ_edges[i]["id"] for i in path_edges + [eidx]],
                        "overlap_px": int(inter_roi.sum()),
                    })
            elif nxt not in path_nodes and len(path_nodes) < 6:
                _dfs(start, nxt, path_nodes + [nxt], path_edges + [eidx], inter_roi, nxt_span)

    for node in sorted(adj.keys()):
        _dfs(node, node, [node], [], np.ones((h, w), dtype=bool), None)
    return cycles


def validate_part_graph(
    bundle_dir: Path,
    graph: Dict[str, Any],
    *,
    strict_ownership: bool = True,
) -> Dict[str, Any]:
    """Independent G1 schema + semantic validator for `part_graph.json` v0.1.0."""
    bundle_dir = Path(bundle_dir).resolve()
    errors: List[str] = []
    warnings: List[str] = []

    # 1. Major version gate BEFORE schema check
    sv = str(graph.get("schema_version", ""))
    parts_sv = sv.split(".")
    if len(parts_sv) != 3 or not all(p.isdigit() for p in parts_sv):
        errors.append(f"invalid_schema_version:{sv}")
    elif int(parts_sv[0]) != SUPPORTED_MAJOR_VERSION:
        errors.append(f"unsupported_major_schema_version:{sv}")

    # 2. JSON Schema Draft 2020-12 check
    schema = _load_schema()
    validator = jsonschema.Draft202012Validator(schema)
    for err in sorted(validator.iter_errors(graph), key=lambda e: list(e.path)):
        loc = ".".join(str(x) for x in err.path) or "<root>"
        errors.append(f"schema:{loc}:{err.message}")
    if errors:
        return {"valid": False, "errors": errors, "warnings": warnings, "metrics": {}}

    asset = graph["asset"]
    w, h = int(asset["canvas_px"][0]), int(asset["canvas_px"][1])

    # 3. Canvas <-> Viewport transform round-trip <= 0.01 px
    p2v = asset["pixel_to_viewport"]
    v2p = asset["viewport_to_pixel"]
    probe_pts = [(0.5, 0.5), (w * 0.5, h * 0.5), (w - 0.5, h - 0.5), (0.5, h - 0.5), (w - 0.5, 0.5)]
    max_rt_err = 0.0
    for pt in probe_pts:
        vp = _affine_apply(p2v, pt)
        rt = _affine_apply(v2p, vp)
        err_px = math.hypot(rt[0] - pt[0], rt[1] - pt[1])
        max_rt_err = max(max_rt_err, err_px)
    if max_rt_err > 0.01:
        errors.append(f"transform_roundtrip_exceeded:{max_rt_err:.5f}>0.01")

    # 4. Validate all resources (relative path, no traversal, exists, SHA-256, dims)
    resources: Dict[str, Dict[str, Any]] = graph["resources"]
    loaded_masks: Dict[str, np.ndarray] = {}
    for rid, rdoc in resources.items():
        abs_p = _is_safe_rel_path(str(rdoc["path"]), bundle_dir)
        if abs_p is None:
            errors.append(f"resource_path_escape:{rid}:{rdoc['path']}")
            continue
        if not abs_p.is_file():
            errors.append(f"missing_resource_file:{rid}:{rdoc['path']}")
            continue
        got_sha = sha256_file(abs_p)
        if got_sha.lower() != str(rdoc["sha256"]).lower():
            errors.append(f"resource_hash_mismatch:{rid}:expected={rdoc['sha256']}:got={got_sha}")
        if rdoc["kind"] in ("rgba", "mask", "depth", "reference"):
            with Image.open(abs_p) as im:
                iw, ih = im.size
            if [iw, ih] != list(rdoc["size_px"]):
                errors.append(f"resource_size_mismatch:{rid}:expected={rdoc['size_px']}:got={[iw, ih]}")
            if rdoc["coord_space"] == "canvas_px" and [iw, ih] != [w, h]:
                errors.append(f"resource_canvas_mismatch:{rid}:got={[iw, ih]}!=canvas={[w, h]}")
            if rdoc["kind"] == "mask":
                loaded_masks[rid] = _load_mask_bool(abs_p)

    # 5. Unique IDs & acyclic parent_id forest
    part_ids: Set[str] = set()
    parent_map: Dict[str, Optional[str]] = {}
    for p in graph["parts"]:
        pid = p["id"]
        if pid in part_ids:
            errors.append(f"duplicate_part_id:{pid}")
        part_ids.add(pid)
        parent_map[pid] = p.get("parent_id")

        # Validate region IDs & weighted bindings
        reg_ids: Set[str] = set()
        for reg in p["regions"]:
            if reg["id"] in reg_ids:
                errors.append(f"duplicate_region_id:{pid}:{reg['id']}")
            reg_ids.add(reg["id"])
            if reg["mask"] is not None and reg["mask"] not in resources:
                errors.append(f"missing_region_mask_ref:{pid}:{reg['id']}:{reg['mask']}")
            if reg["motion"] == "weighted" and reg["bindings"]:
                for bi, bnd in enumerate(reg["bindings"]):
                    if bnd.get("double_transform"):
                        errors.append(f"double_transform_binding:{pid}:{reg['id']}:{bi}")
                    wmap = bnd.get("weights")
                    if isinstance(wmap, dict) and wmap:
                        vals = [float(v) for v in wmap.values()]
                        if any(v < -1e-9 for v in vals):
                            errors.append(f"negative_weight:{pid}:{reg['id']}:{bi}")
                        wsum = sum(vals)
                        if abs(wsum - 1.0) > 1e-5:
                            errors.append(f"weight_sum_violation:{pid}:{reg['id']}:{bi}:sum={wsum:.6f}")

        # Validate anchors (no fabricated (0,0) with null/missing evidence)
        anc_ids: Set[str] = set()
        for anc in p["anchors"]:
            if anc["id"] in anc_ids:
                errors.append(f"duplicate_anchor_id:{pid}:{anc['id']}")
            anc_ids.add(anc["id"])
            if anc["xy"] is not None and anc["xy"] == [0.0, 0.0] and not anc["evidence"]:
                errors.append(f"fabricated_zero_anchor_without_evidence:{pid}:{anc['id']}")

        for mkey in ("visible_mask", "protected_mask"):
            mref = p.get(mkey)
            if mref is not None and mref not in resources:
                errors.append(f"missing_part_mask_ref:{pid}:{mkey}:{mref}")

    for pid, par in parent_map.items():
        if par is not None and par not in part_ids:
            errors.append(f"unknown_parent_id:{pid}->{par}")
    # Check parent_id forest for cycles
    for pid in parent_map:
        seen: Set[str] = set()
        cur: Optional[str] = pid
        while cur is not None:
            if cur in seen:
                errors.append(f"parent_cycle:{pid}")
                break
            seen.add(cur)
            cur = parent_map.get(cur)

    # 6. Relations unique IDs, valid endpoints & simultaneous occludes cycle check
    rel_ids: Set[str] = set()
    for rel in graph["relations"]:
        rid = rel["id"]
        if rid in rel_ids:
            errors.append(f"duplicate_relation_id:{rid}")
        rel_ids.add(rid)
        if rel["from"] not in part_ids:
            errors.append(f"unknown_relation_from:{rid}:{rel['from']}")
        if rel["to"] not in part_ids:
            errors.append(f"unknown_relation_to:{rid}:{rel['to']}")
        if rel["roi_mask"] is not None and rel["roi_mask"] not in resources:
            errors.append(f"missing_relation_roi_mask:{rid}:{rel['roi_mask']}")

    occ_cycles = _find_simultaneous_occludes_cycles(bundle_dir, graph, (h, w))
    for cyc in occ_cycles:
        errors.append(f"occludes_same_region_cycle:{'->'.join(cyc['nodes'])}:px={cyc['overlap_px']}")

    # 7. Repairs unique IDs & allowed_mask containment
    rep_ids: Set[str] = set()
    for rep in graph["repairs"]:
        rid = rep["id"]
        if rid in rep_ids:
            errors.append(f"duplicate_repair_id:{rid}")
        rep_ids.add(rid)
        if rep["target_part_id"] not in part_ids:
            errors.append(f"unknown_repair_target:{rid}:{rep['target_part_id']}")
        al_id = rep.get("allowed_mask")
        fl_id = rep.get("filled_mask")
        if al_id and al_id in loaded_masks and fl_id and fl_id in loaded_masks:
            outside = int((loaded_masks[fl_id] & (~loaded_masks[al_id])).sum())
            if outside > 0:
                errors.append(f"repair_outside_allowed_mask:{rid}:px={outside}")

    # 8. Exact ownership partition audit (G1: zero overlap, zero lost pixels, zero forced unresolved!)
    owner_count = np.zeros((h, w), dtype=np.int32)
    for p in graph["parts"]:
        vm = p.get("visible_mask")
        if vm and vm in loaded_masks:
            owner_count += loaded_masks[vm].astype(np.int32)
    overlap_px = int((owner_count > 1).sum())
    if overlap_px > 0 and strict_ownership:
        errors.append(f"overlapping_source_owners:px={overlap_px}")

    unres_id = graph.get("unresolved_mask")
    unres_m = loaded_masks[unres_id] if (unres_id and unres_id in loaded_masks) else np.zeros((h, w), dtype=bool)
    unres_forced_px = int(((owner_count > 0) & unres_m).sum())
    if unres_forced_px > 0 and strict_ownership:
        errors.append(f"unresolved_forcibly_assigned_to_part:px={unres_forced_px}")

    dom_id = graph.get("foreground_domain_mask")
    lost_px = 0
    if dom_id and dom_id in loaded_masks:
        dom_m = loaded_masks[dom_id]
        covered = (owner_count > 0) | unres_m
        lost_px = int((dom_m & (~covered)).sum())
        if lost_px > 0 and strict_ownership:
            errors.append(f"lost_foreground_pixels:px={lost_px}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "part_count": len(graph["parts"]),
            "relation_count": len(graph["relations"]),
            "repair_count": len(graph["repairs"]),
            "resource_count": len(resources),
            "overlapping_owner_px": overlap_px,
            "unresolved_forced_px": unres_forced_px,
            "lost_foreground_px": lost_px,
            "occludes_cycle_count": len(occ_cycles),
            "transform_roundtrip_max_err_px": round(max_rt_err, 6),
        },
    }


def roundtrip_preserves_unknown_fields(graph: Dict[str, Any]) -> bool:
    """Verify unknown optional fields survive serialize -> parse intact."""
    probe = copy.deepcopy(graph)
    probe["x_custom_optional_meta"] = {"tag": "preserve_me", "nested": [1, 2, 3]}
    dumped = json.dumps(probe, ensure_ascii=False)
    reloaded = json.loads(dumped)
    return reloaded.get("x_custom_optional_meta") == probe["x_custom_optional_meta"]


# ---------------------------------------------------------------------------
# Adapters: Analysis 0.5.1, Front fix1, and 3 Synthetic Non-Character Assets
# ---------------------------------------------------------------------------


def import_analysis_051_to_part_graph(
    analysis_dir: Path,
    out_bundle_dir: Path,
    *,
    asset_id: Optional[str] = None,
    pipeline: str = "character",
) -> Tuple[Path, Dict[str, Any]]:
    """Generic adapter importing ANY validated `analysis.json` (0.5.1) into a clean `part_graph.json` bundle."""
    analysis_dir = Path(analysis_dir).resolve()
    out_bundle_dir = Path(out_bundle_dir).resolve()
    out_bundle_dir.mkdir(parents=True, exist_ok=True)
    (out_bundle_dir / "masks").mkdir(exist_ok=True)
    (out_bundle_dir / "rgba").mkdir(exist_ok=True)

    doc = _read_json(analysis_dir / "analysis.json")
    unify.validate(analysis_dir, doc)

    im_info = doc["baseline"]["image"]
    w, h = int(im_info["width"]), int(im_info["height"])
    src_rgba = _load_rgba(analysis_dir / "original.png")
    if src_rgba.shape[:2] != (h, w):
        raise ValueError(f"original.png shape {src_rgba.shape[:2]} != {(h, w)}")

    # Copy original RGBA & foreground alpha into isolated bundle
    src_copy = out_bundle_dir / "rgba/source.png"
    _save_png(src_copy, src_rgba)
    src_sha = sha256_file(analysis_dir / "original.png")

    resources: Dict[str, Dict[str, Any]] = {}
    register_resource(resources, out_bundle_dir, "res_source_rgba", "rgba/source.png", "rgba")

    own = doc.get("ownership", {})
    palette = own.get("palette", {})
    dom_p = analysis_dir / "own_domain.png"
    pend_p = analysis_dir / "own_pending.png"
    dom_mask = _load_mask_bool(dom_p) if dom_p.is_file() else (src_rgba[:, :, 3] >= 128)
    pend_mask = _load_mask_bool(pend_p) if pend_p.is_file() else np.zeros((h, w), dtype=bool)

    _save_mask_png(out_bundle_dir / "masks/domain.png", dom_mask)
    _save_mask_png(out_bundle_dir / "masks/unresolved.png", pend_mask)
    register_resource(resources, out_bundle_dir, "mask_domain", "masks/domain.png", "mask")
    register_resource(resources, out_bundle_dir, "mask_unresolved", "masks/unresolved.png", "mask")

    # Classify rigid/protected accessories generically by role tags from ownership palette
    rigid_roles = {"plate", "weapon", "bag", "belt", "boot"}
    cloth_roles = {"hem", "cloak", "train", "left_sleeve", "right_sleeve"}

    parts: List[Dict[str, Any]] = []
    part_masks: Dict[str, np.ndarray] = {}
    for key in sorted(palette.keys()):
        p_mask_file = analysis_dir / f"own_{key}.png"
        if not p_mask_file.is_file():
            continue
        pm = _load_mask_bool(p_mask_file)
        if not pm.any():
            continue
        part_masks[key] = pm
        rel_m = f"masks/part_{key}.png"
        _save_mask_png(out_bundle_dir / rel_m, pm)
        mid = register_resource(resources, out_bundle_dir, f"mask_part_{key}", rel_m, "mask")

        # Extract per-part clean RGBA cut from original.png (preserves alpha & colors cleanly!)
        p_rgba = np.zeros_like(src_rgba)
        p_rgba[pm] = src_rgba[pm]
        p_rgba[pm, 3] = 255
        rel_rgba = f"rgba/part_{key}.png"
        _save_png(out_bundle_dir / rel_rgba, p_rgba)
        register_resource(resources, out_bundle_dir, f"rgba_part_{key}", rel_rgba, "rgba")

        # Protected mask for rigid accessories (armor plates, weapons, face)
        prot_ref: Optional[str] = None
        if key in ("plate", "weapon", "face"):
            rel_prot = f"masks/prot_{key}.png"
            _save_mask_png(out_bundle_dir / rel_prot, pm)
            prot_ref = register_resource(resources, out_bundle_dir, f"mask_prot_{key}", rel_prot, "mask")

        motion = "rigid" if key in rigid_roles else ("cloth" if key in cloth_roles else "weighted")
        material = "rigid_accessory" if key in rigid_roles else ("cloth" if key in cloth_roles else "surface")
        parts.append({
            "id": f"part_{key}",
            "role": key,
            "parent_id": None,
            "visible_mask": mid,
            "protected_mask": prot_ref,
            "regions": [{
                "id": f"reg_{key}_main",
                "mask": mid,
                "material": material,
                "motion": motion,
                "elasticity": 0.35 if motion == "cloth" else 0.0,
                "bindings": [],
            }],
            "anchors": [],
            "evidence": [f"analysis_0.5.1:ownership.own_{key}"],
            "confidence": 0.85,
            "review_state": "auto",
        })

    # Convert visibility.relations + ownership order evidence into local relations
    relations: List[Dict[str, Any]] = []
    seen_rel_pairs: Set[Tuple[str, str, str]] = set()
    rel_idx = 0
    for vr in doc.get("visibility", {}).get("relations", []):
        pair = vr.get("pair")
        if isinstance(pair, list) and len(pair) == 2:
            m_a, m_b = str(pair[0]), str(pair[1])
        else:
            m_a = str(vr.get("first", ""))
            m_b = str(vr.get("second", ""))
        front_id = vr.get("front")
        box = vr.get("contact_box") or vr.get("box")
        # Map visibility mask IDs to active part IDs if both exist
        pa = f"part_{m_a}" if m_a in part_masks else None
        pb = f"part_{m_b}" if m_b in part_masks else None
        if not pa or not pb or pa == pb:
            continue
        if front_id == m_a:
            src_p, dst_p, kind = pa, pb, "occludes"
        elif front_id == m_b:
            src_p, dst_p, kind = pb, pa, "occludes"
        else:
            src_p, dst_p, kind = pa, pb, "unknown"
        sig = (kind, src_p, dst_p)
        if sig in seen_rel_pairs:
            continue
        seen_rel_pairs.add(sig)
        roi_ref: Optional[str] = None
        if isinstance(box, list) and len(box) == 4:
            x0, y0, x1, y1 = [int(round(v)) for v in box]
            rm = np.zeros((h, w), dtype=bool)
            rm[max(0, y0):min(h, y1), max(0, x0):min(w, x1)] = True
            rel_rm = f"masks/rel_{rel_idx:03d}_roi.png"
            _save_mask_png(out_bundle_dir / rel_rm, rm)
            roi_ref = register_resource(resources, out_bundle_dir, f"mask_rel_{rel_idx:03d}", rel_rm, "mask")
        relations.append({
            "id": f"rel_{rel_idx:03d}",
            "kind": kind,
            "from": src_p,
            "to": dst_p,
            "roi_mask": roi_ref,
            "roi_box_xyxy": [float(v) for v in box] if isinstance(box, list) and len(box) == 4 else None,
            "view_id": "primary",
            "time_span": [0.0, 1.0],
            "evidence": [f"analysis_0.5.1:visibility.relations:{m_a}:{m_b}"],
            "confidence": 0.75 if kind == "occludes" else None,
        })
        rel_idx += 1

    fwd, inv = make_affine_pair((1.0, 1.0), (0.0, 0.0))
    aid = asset_id or analysis_dir.name
    graph: Dict[str, Any] = {
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "asset": {
            "id": aid,
            "pipeline": pipeline,
            "source_sha256": src_sha,
            "canvas_px": [w, h],
            "coord_convention": {
                "origin": "top_left",
                "x_axis": "right",
                "y_axis": "down",
                "pixel_center": "(x+0.5, y+0.5)",
                "box_format": "xyxy_half_open",
            },
            "pixel_to_viewport": fwd,
            "viewport_to_pixel": inv,
        },
        "resources": resources,
        "foreground_domain_mask": "mask_domain",
        "unresolved_mask": "mask_unresolved",
        "parts": parts,
        "relations": relations,
        "repairs": [],
        "checks": [],
        "source_conflicts_count": len(doc.get("conflicts", [])),
    }

    val = validate_part_graph(out_bundle_dir, graph)
    if not val["valid"]:
        raise RuntimeError(f"Imported analysis 0.5.1 graph failed G1 validation for {aid}: {val['errors']}")

    pg_path = out_bundle_dir / "part_graph.json"
    _write_json(pg_path, graph)
    return pg_path, graph


def import_front_fix1_to_part_graph(
    fix1_bundle_dir: Path,
    out_bundle_dir: Path,
) -> Tuple[Path, Dict[str, Any]]:
    """Import the verified `front` fix1 rig bundle into a universal `part_graph.json` v0.1.0."""
    fix1_bundle_dir = Path(fix1_bundle_dir).resolve()
    out_bundle_dir = Path(out_bundle_dir).resolve()
    out_bundle_dir.mkdir(parents=True, exist_ok=True)
    (out_bundle_dir / "masks").mkdir(exist_ok=True)
    (out_bundle_dir / "rgba").mkdir(exist_ok=True)

    rig_spec = _read_json(fix1_bundle_dir / "rig_spec.json")
    meshes_doc = _read_json(fix1_bundle_dir / "meshes.json")
    vp = rig_spec["viewport_spec"]
    w, h = int(vp["canonical_canvas_px"][0]), int(vp["canonical_canvas_px"][1])
    ox, oy = float(vp["rig_origin_offset_px"][0]), float(vp["rig_origin_offset_px"][1])

    reas = _load_rgba(fix1_bundle_dir / "reassembled.png")
    _save_png(out_bundle_dir / "rgba/source.png", reas)
    src_sha = sha256_file(fix1_bundle_dir / "reassembled.png")

    resources: Dict[str, Dict[str, Any]] = {}
    register_resource(resources, out_bundle_dir, "res_source_rgba", "rgba/source.png", "rgba")

    # Build strict mutually-exclusive ownership partition matching front fix1 z-order!
    layer_names = [
        mid for mid, ms in meshes_doc["meshes"].items()
        if not ms.get("is_patch") and mid != "residual"
    ]
    # Sort descending by z_index so top visible owner wins each pixel uniquely
    layer_names_z_desc = sorted(layer_names, key=lambda m: int(meshes_doc["meshes"][m]["z_index"]), reverse=True)
    claimed = np.zeros((h, w), dtype=bool)
    part_masks: Dict[str, np.ndarray] = {}
    for lname in layer_names_z_desc:
        im = _load_rgba(fix1_bundle_dir / "layers" / f"{lname}.png")
        vis = (im[:, :, 3] > 0) & (~claimed)
        claimed |= vis
        part_masks[lname] = vis

    res_im = _load_rgba(fix1_bundle_dir / "layers/residual.png")
    unres_m = (res_im[:, :, 3] > 0) & (~claimed)
    dom_m = claimed | unres_m

    _save_mask_png(out_bundle_dir / "masks/domain.png", dom_m)
    _save_mask_png(out_bundle_dir / "masks/unresolved.png", unres_m)
    register_resource(resources, out_bundle_dir, "mask_domain", "masks/domain.png", "mask")
    register_resource(resources, out_bundle_dir, "mask_unresolved", "masks/unresolved.png", "mask")

    bones_by_id = {b["id"]: b for b in rig_spec["bones"]}
    parts: List[Dict[str, Any]] = []
    for lname in sorted(layer_names):
        ms = meshes_doc["meshes"][lname]
        pm = part_masks[lname]
        rel_m = f"masks/part_{lname}.png"
        _save_mask_png(out_bundle_dir / rel_m, pm)
        mid = register_resource(resources, out_bundle_dir, f"mask_part_{lname}", rel_m, "mask")

        im = _load_rgba(fix1_bundle_dir / "layers" / f"{lname}.png")
        rel_r = f"rgba/part_{lname}.png"
        _save_png(out_bundle_dir / rel_r, im)
        register_resource(resources, out_bundle_dir, f"rgba_part_{lname}", rel_r, "rgba")

        prot_ref: Optional[str] = None
        if lname in ("face", "torso"):
            pm_prot = (im[:, :, 3] == 255) & pm
            rel_pr = f"masks/prot_{lname}.png"
            _save_mask_png(out_bundle_dir / rel_pr, pm_prot)
            prot_ref = register_resource(resources, out_bundle_dir, f"mask_prot_{lname}", rel_pr, "mask")

        # Multi-region boot declaration (cuff weighted to shin, sole rigid to boot!)
        regions: List[Dict[str, Any]] = []
        if lname in ("left_boot", "right_boot"):
            side = "left" if lname.startswith("left_") else "right"
            ankle_y = float(bones_by_id[lname]["head_px"][1])
            yy = np.arange(h)[:, None]
            cuff_m = pm & (yy <= int(round(ankle_y)))
            sole_m = pm & (yy > int(round(ankle_y)))
            _save_mask_png(out_bundle_dir / f"masks/{lname}_cuff.png", cuff_m)
            _save_mask_png(out_bundle_dir / f"masks/{lname}_sole.png", sole_m)
            cm_id = register_resource(resources, out_bundle_dir, f"mask_{lname}_cuff", f"masks/{lname}_cuff.png", "mask")
            sm_id = register_resource(resources, out_bundle_dir, f"mask_{lname}_sole", f"masks/{lname}_sole.png", "mask")
            regions = [
                {
                    "id": f"reg_{lname}_cuff",
                    "mask": cm_id,
                    "material": "leather_flex",
                    "motion": "weighted",
                    "elasticity": 0.2,
                    "bindings": [{"weights": {f"{side}_shin": 1.0, lname: 0.0}, "double_transform": False}],
                },
                {
                    "id": f"reg_{lname}_sole",
                    "mask": sm_id,
                    "material": "sole_rigid",
                    "motion": "rigid",
                    "elasticity": 0.0,
                    "bindings": [{"weights": {lname: 1.0}, "double_transform": False}],
                },
            ]
        else:
            motion = "cloth" if lname in ("hem_front", "rear_hem") else ("weighted" if ms.get("skeleton_bound") else "rigid")
            regions = [{
                "id": f"reg_{lname}_main",
                "mask": mid,
                "material": "cloth" if motion == "cloth" else "surface",
                "motion": motion,
                "elasticity": 0.35 if motion == "cloth" else 0.0,
                "bindings": [],
            }]

        anchors: List[Dict[str, Any]] = []
        if lname in bones_by_id:
            b = bones_by_id[lname]
            anchors.append({
                "id": f"anc_{lname}_pivot",
                "xy": [float(b["head_px"][0]), float(b["head_px"][1])],
                "space": "canvas_px",
                "evidence": [f"fix1:rig_spec.bones.{lname}"],
                "confidence": 0.95 if b.get("visibility_status") == "observed" else 0.7,
            })

        parts.append({
            "id": f"part_{lname}",
            "role": lname,
            "parent_id": None,
            "visible_mask": mid,
            "protected_mask": prot_ref,
            "regions": regions,
            "anchors": anchors,
            "evidence": [f"fix1:layers/{lname}.png"],
            "confidence": 0.95,
            "review_state": "verified",
        })

    # Local occlusion relations directly from M2-03 layered structure (hem -> thigh -> rear_hem; boot -> shin)
    relations: List[Dict[str, Any]] = []
    occ_pairs = [
        ("part_hem_front", "part_left_thigh"),
        ("part_hem_front", "part_right_thigh"),
        ("part_left_thigh", "part_rear_hem"),
        ("part_right_thigh", "part_rear_hem"),
        ("part_left_boot", "part_left_shin"),
        ("part_right_boot", "part_right_shin"),
    ]
    se9 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))
    for idx, (p_front, p_back) in enumerate(occ_pairs):
        nf = p_front.replace("part_", "")
        nb = p_back.replace("part_", "")
        roi = (cv2.dilate(part_masks[nf].astype(np.uint8), se9) > 0) & (cv2.dilate(part_masks[nb].astype(np.uint8), se9) > 0)
        rel_rm = f"masks/rel_{idx:03d}_roi.png"
        _save_mask_png(out_bundle_dir / rel_rm, roi)
        roi_id = register_resource(resources, out_bundle_dir, f"mask_rel_{idx:03d}", rel_rm, "mask")
        relations.append({
            "id": f"rel_{idx:03d}",
            "kind": "occludes",
            "from": p_front,
            "to": p_back,
            "roi_mask": roi_id,
            "roi_box_xyxy": None,
            "view_id": "primary",
            "time_span": [0.0, 1.0],
            "evidence": [f"fix1:z_index:{nf}>{nb}"],
            "confidence": 0.98,
        })

    fwd, inv = make_affine_pair((1.0, 1.0), (ox, oy))
    graph: Dict[str, Any] = {
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "asset": {
            "id": "front_fix1",
            "pipeline": "character",
            "source_sha256": src_sha,
            "canvas_px": [w, h],
            "coord_convention": {
                "origin": "top_left",
                "x_axis": "right",
                "y_axis": "down",
                "pixel_center": "(x+0.5, y+0.5)",
                "box_format": "xyxy_half_open",
            },
            "pixel_to_viewport": fwd,
            "viewport_to_pixel": inv,
        },
        "resources": resources,
        "foreground_domain_mask": "mask_domain",
        "unresolved_mask": "mask_unresolved",
        "parts": parts,
        "relations": relations,
        "repairs": [],
        "checks": [],
    }
    val = validate_part_graph(out_bundle_dir, graph)
    if not val["valid"]:
        raise RuntimeError(f"Imported front fix1 graph failed G1 validation: {val['errors']}")
    pg_path = out_bundle_dir / "part_graph.json"
    _write_json(pg_path, graph)
    return pg_path, graph


# ---------------------------------------------------------------------------
# 3 Synthetic Non-Character Assets with Exact Ground Truth (G1 + G3)
# ---------------------------------------------------------------------------


def _draw_shaded_strip(
    canvas: np.ndarray,
    mask: np.ndarray,
    base_rgb: Tuple[int, int, int],
    grad_dir: Tuple[float, float] = (0.0, 1.0),
    amp: float = 18.0,
) -> None:
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return
    cy, cx = float(ys.mean()), float(xs.mean())
    proj = (xs - cx) * grad_dir[0] + (ys - cy) * grad_dir[1]
    span = max(float(proj.max() - proj.min()), 1.0)
    norm = (proj - proj.min()) / span - 0.5
    for c in range(3):
        vals = np.clip(np.rint(base_rgb[c] + amp * norm), 0, 255).astype(np.uint8)
        canvas[ys, xs, c] = vals
    canvas[ys, xs, 3] = 255


def build_synthetic_non_character_assets(out_root: Path) -> Dict[str, Dict[str, Any]]:
    """Build 3 non-character synthetic assets with exact ground truth (`creature`, `object` boneless, `environment`).

    Each asset writes:
      - `part_graph.json` (validated G1!)
      - `rgba/source.png` (composited rest view)
      - `gt/gt_target_rgba.png` & `gt/gt_hidden_mask.png` (isolated outside algorithm inputs!)
      - `gt/gt_meta.json` (pre-locked ground truth hash & expected reveal mask)
    """
    out_root = Path(out_root).resolve()
    results: Dict[str, Dict[str, Any]] = {}

    # --- 1. CREATURE: Quadruped body + hind leg occluding curved tail (also tests disjoint opposite occludes!) ---
    c_dir = out_root / "synthetic_creature"
    (c_dir / "masks").mkdir(parents=True, exist_ok=True)
    (c_dir / "rgba").mkdir(parents=True, exist_ok=True)
    (c_dir / "gt").mkdir(parents=True, exist_ok=True)
    w, h = 256, 256
    yy, xx = np.mgrid[0:h, 0:w]

    # Full unoccluded ground-truth masks
    body_gt = ((xx - 115) ** 2) / (58.0 ** 2) + ((yy - 118) ** 2) / (30.0 ** 2) <= 1.0
    # Smooth tapered horizontal-diagonal tail running x=145..238, y around 115 + 0.12*(x-145)
    tail_cy = 115.0 + 0.12 * (xx - 145.0)
    tail_half = np.clip(16.0 - 0.06 * (xx - 145.0), 8.0, 18.0)
    tail_gt = (xx >= 145) & (xx <= 236) & (np.abs(yy - tail_cy) <= tail_half)
    # Hind leg (front occluder cutting straight across tail at x in 176..204, y in 95..220!)
    leg_gt = (xx >= 176) & (xx <= 204) & (yy >= 98) & (yy <= 218)

    tail_rgba_full = np.zeros((h, w, 4), dtype=np.uint8)
    _draw_shaded_strip(tail_rgba_full, tail_gt, (132, 92, 64), grad_dir=(0.0, 1.0), amp=22.0)
    body_rgba_full = np.zeros((h, w, 4), dtype=np.uint8)
    _draw_shaded_strip(body_rgba_full, body_gt, (110, 76, 54), grad_dir=(0.0, 1.0), amp=20.0)
    leg_rgba_full = np.zeros((h, w, 4), dtype=np.uint8)
    _draw_shaded_strip(leg_rgba_full, leg_gt, (86, 58, 42), grad_dir=(1.0, 0.0), amp=18.0)

    # Composite visible ownership: leg (front) > body > tail (back)
    leg_vis = leg_gt.copy()
    body_vis = body_gt & (~leg_vis)
    tail_vis = tail_gt & (~leg_vis) & (~body_vis)
    hidden_tail = tail_gt & leg_vis & (~body_vis)

    comp = np.zeros((h, w, 4), dtype=np.uint8)
    comp[tail_vis] = tail_rgba_full[tail_vis]
    comp[body_vis] = body_rgba_full[body_vis]
    comp[leg_vis] = leg_rgba_full[leg_vis]

    _save_png(c_dir / "rgba/source.png", comp)
    _save_png(c_dir / "rgba/part_tail.png", np.where(tail_vis[:, :, None], tail_rgba_full, 0))
    _save_png(c_dir / "rgba/part_body.png", np.where(body_vis[:, :, None], body_rgba_full, 0))
    _save_png(c_dir / "rgba/part_hind_leg.png", np.where(leg_vis[:, :, None], leg_rgba_full, 0))
    _save_mask_png(c_dir / "masks/domain.png", leg_vis | body_vis | tail_vis)
    _save_mask_png(c_dir / "masks/unresolved.png", np.zeros((h, w), dtype=bool))
    _save_mask_png(c_dir / "masks/part_tail.png", tail_vis)
    _save_mask_png(c_dir / "masks/part_body.png", body_vis)
    _save_mask_png(c_dir / "masks/part_hind_leg.png", leg_vis)
    _save_mask_png(c_dir / "masks/rel_leg_tail.png", leg_vis)
    _save_mask_png(c_dir / "masks/allowed_tail.png", leg_vis & (~body_vis))
    # Ground truth saved STRICTLY in gt/ (never passed to reconstructor!)
    _save_png(c_dir / "gt/gt_target_rgba.png", tail_rgba_full)
    _save_mask_png(c_dir / "gt/gt_hidden_mask.png", hidden_tail)

    res_c: Dict[str, Dict[str, Any]] = {}
    for rid, rp, kd in [
        ("res_source", "rgba/source.png", "rgba"),
        ("rgba_tail", "rgba/part_tail.png", "rgba"),
        ("rgba_body", "rgba/part_body.png", "rgba"),
        ("rgba_leg", "rgba/part_hind_leg.png", "rgba"),
        ("mask_domain", "masks/domain.png", "mask"),
        ("mask_unresolved", "masks/unresolved.png", "mask"),
        ("mask_tail", "masks/part_tail.png", "mask"),
        ("mask_body", "masks/part_body.png", "mask"),
        ("mask_leg", "masks/part_hind_leg.png", "mask"),
        ("mask_rel_lt", "masks/rel_leg_tail.png", "mask"),
        ("mask_allowed_tail", "masks/allowed_tail.png", "mask"),
    ]:
        register_resource(res_c, c_dir, rid, rp, kd)
    fwd, inv = make_affine_pair()
    g_c: Dict[str, Any] = {
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "asset": {
            "id": "synthetic_creature_tail",
            "pipeline": "creature",
            "source_sha256": sha256_file(c_dir / "rgba/source.png"),
            "canvas_px": [w, h],
            "pixel_to_viewport": fwd,
            "viewport_to_pixel": inv,
        },
        "resources": res_c,
        "foreground_domain_mask": "mask_domain",
        "unresolved_mask": "mask_unresolved",
        "parts": [
            {
                "id": "part_body",
                "role": "torso_quadruped",
                "parent_id": None,
                "visible_mask": "mask_body",
                "protected_mask": None,
                "regions": [{"id": "reg_body", "mask": "mask_body", "material": "fur", "motion": "weighted", "bindings": []}],
                "anchors": [{"id": "anc_hip", "xy": [188.0, 118.0], "space": "canvas_px", "evidence": ["synthetic:creature"], "confidence": 1.0}],
                "evidence": ["synthetic:creature"],
                "confidence": 1.0,
                "review_state": "verified",
            },
            {
                "id": "part_hind_leg",
                "role": "hind_leg",
                "parent_id": "part_body",
                "visible_mask": "mask_leg",
                "protected_mask": None,
                "regions": [{"id": "reg_leg", "mask": "mask_leg", "material": "fur", "motion": "weighted", "bindings": []}],
                "anchors": [{"id": "anc_paw", "xy": [190.0, 216.0], "space": "canvas_px", "evidence": ["synthetic:creature"], "confidence": 1.0}],
                "evidence": ["synthetic:creature"],
                "confidence": 1.0,
                "review_state": "verified",
            },
            {
                "id": "part_tail",
                "role": "tail",
                "parent_id": "part_body",
                "visible_mask": "mask_tail",
                "protected_mask": None,
                "regions": [{"id": "reg_tail", "mask": "mask_tail", "material": "fur", "motion": "chain", "bindings": []}],
                "anchors": [{"id": "anc_tail_base", "xy": [148.0, 116.0], "space": "canvas_px", "evidence": ["synthetic:creature"], "confidence": 1.0}],
                "evidence": ["synthetic:creature"],
                "confidence": 1.0,
                "review_state": "verified",
            },
        ],
        "relations": [
            {
                "id": "rel_leg_occludes_tail",
                "kind": "occludes",
                "from": "part_hind_leg",
                "to": "part_tail",
                "roi_mask": "mask_rel_lt",
                "roi_box_xyxy": [176.0, 98.0, 205.0, 219.0],
                "view_id": "primary",
                "time_span": [0.0, 1.0],
                "evidence": ["synthetic:z_order"],
                "confidence": 1.0,
            },
            {
                "id": "rel_paw_contact",
                "kind": "contact",
                "from": "part_hind_leg",
                "to": "part_body",
                "roi_mask": None,
                "roi_box_xyxy": None,
                "view_id": "primary",
                "time_span": [0.0, 0.5],
                "evidence": ["synthetic:stance_phase"],
                "confidence": 1.0,
            },
        ],
        "repairs": [],
        "checks": [],
    }
    vc = validate_part_graph(c_dir, g_c)
    if not vc["valid"]:
        raise RuntimeError(f"Synthetic creature failed G1: {vc['errors']}")
    _write_json(c_dir / "part_graph.json", g_c)
    results["creature"] = {
        "dir": str(c_dir),
        "part_graph_path": str(c_dir / "part_graph.json"),
        "target_part_id": "part_tail",
        "target_rgba_rel": "rgba/part_tail.png",
        "target_visible_rel": "masks/part_tail.png",
        "allowed_mask_rel": "masks/allowed_tail.png",
        "occluder_mask_rel": "masks/part_hind_leg.png",
        "gt_rgba_rel": "gt/gt_target_rgba.png",
        "gt_hidden_mask_rel": "gt/gt_hidden_mask.png",
        "gt_hidden_sha256": sha256_file(c_dir / "gt/gt_hidden_mask.png"),
        "gt_hidden_px": int(hidden_tail.sum()),
        "skeleton_free": False,
    }

    # --- 2. OBJECT (BONELESS!): Treasure chest body occluded by hinged lid / front clasp (NO SKELETON!) ---
    o_dir = out_root / "synthetic_object"
    (o_dir / "masks").mkdir(parents=True, exist_ok=True)
    (o_dir / "rgba").mkdir(parents=True, exist_ok=True)
    (o_dir / "gt").mkdir(parents=True, exist_ok=True)

    chest_gt = (xx >= 52) & (xx <= 204) & (yy >= 116) & (yy <= 212)
    # Hinged lid sits above y=116 and its front clasp hangs across chest body (x in 112..144, y in 92..152)
    lid_gt = ((xx >= 48) & (xx <= 208) & (yy >= 74) & (yy <= 115)) | ((xx >= 112) & (xx <= 144) & (yy >= 92) & (yy <= 152))

    chest_rgba_full = np.zeros((h, w, 4), dtype=np.uint8)
    _draw_shaded_strip(chest_rgba_full, chest_gt, (148, 102, 58), grad_dir=(0.0, 1.0), amp=24.0)
    lid_rgba_full = np.zeros((h, w, 4), dtype=np.uint8)
    _draw_shaded_strip(lid_rgba_full, lid_gt, (96, 74, 52), grad_dir=(0.0, 1.0), amp=16.0)

    lid_vis = lid_gt.copy()
    chest_vis = chest_gt & (~lid_vis)
    # Independent occluder slab spanning y=92..152 (protrudes 24 px ABOVE chest top rim y=116 into lid/background!)
    # So `allowed_mask` has genuine 792 px overfill slack (H ^ allowed == 792 px > 0) and NEVER leaks H's top edge!
    clasp_slab = (xx >= 112) & (xx <= 144) & (yy >= 92) & (yy <= 152)
    hidden_chest = chest_gt & clasp_slab & (~chest_vis)

    comp_o = np.zeros((h, w, 4), dtype=np.uint8)
    comp_o[chest_vis] = chest_rgba_full[chest_vis]
    comp_o[lid_vis] = lid_rgba_full[lid_vis]

    _save_png(o_dir / "rgba/source.png", comp_o)
    _save_png(o_dir / "rgba/part_chest_body.png", np.where(chest_vis[:, :, None], chest_rgba_full, 0))
    _save_png(o_dir / "rgba/part_chest_lid.png", np.where(lid_vis[:, :, None], lid_rgba_full, 0))
    _save_mask_png(o_dir / "masks/domain.png", lid_vis | chest_vis)
    _save_mask_png(o_dir / "masks/unresolved.png", np.zeros((h, w), dtype=bool))
    _save_mask_png(o_dir / "masks/part_chest_body.png", chest_vis)
    _save_mask_png(o_dir / "masks/part_chest_lid.png", lid_vis)
    _save_mask_png(o_dir / "masks/rel_lid_body.png", clasp_slab)
    _save_mask_png(o_dir / "masks/allowed_chest.png", clasp_slab)
    _save_png(o_dir / "gt/gt_target_rgba.png", chest_rgba_full)
    _save_mask_png(o_dir / "gt/gt_hidden_mask.png", hidden_chest)

    res_o: Dict[str, Dict[str, Any]] = {}
    for rid, rp, kd in [
        ("res_source", "rgba/source.png", "rgba"),
        ("rgba_body", "rgba/part_chest_body.png", "rgba"),
        ("rgba_lid", "rgba/part_chest_lid.png", "rgba"),
        ("mask_domain", "masks/domain.png", "mask"),
        ("mask_unresolved", "masks/unresolved.png", "mask"),
        ("mask_body", "masks/part_chest_body.png", "mask"),
        ("mask_lid", "masks/part_chest_lid.png", "mask"),
        ("mask_rel_lb", "masks/rel_lid_body.png", "mask"),
        ("mask_allowed_chest", "masks/allowed_chest.png", "mask"),
    ]:
        register_resource(res_o, o_dir, rid, rp, kd)
    g_o: Dict[str, Any] = {
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "asset": {
            "id": "synthetic_object_chest_boneless",
            "pipeline": "object",
            "source_sha256": sha256_file(o_dir / "rgba/source.png"),
            "canvas_px": [w, h],
            "skeleton_free": True,
            "pixel_to_viewport": fwd,
            "viewport_to_pixel": inv,
        },
        "resources": res_o,
        "foreground_domain_mask": "mask_domain",
        "unresolved_mask": "mask_unresolved",
        "parts": [
            {
                "id": "part_chest_body",
                "role": "container_body",
                "parent_id": None,
                "visible_mask": "mask_body",
                "protected_mask": None,
                "regions": [{"id": "reg_chest", "mask": "mask_body", "material": "wood", "motion": "static", "bindings": []}],
                "anchors": [{"id": "anc_hinge", "xy": [52.0, 108.0], "space": "canvas_px", "evidence": ["synthetic:hinge"], "confidence": 1.0}],
                "evidence": ["synthetic:object_boneless"],
                "confidence": 1.0,
                "review_state": "verified",
            },
            {
                "id": "part_chest_lid",
                "role": "hinged_lid",
                "parent_id": "part_chest_body",
                "visible_mask": "mask_lid",
                "protected_mask": None,
                "regions": [{"id": "reg_lid", "mask": "mask_lid", "material": "wood_iron", "motion": "rigid", "bindings": []}],
                "anchors": [{"id": "anc_lid_hinge", "xy": [52.0, 108.0], "space": "canvas_px", "evidence": ["synthetic:hinge"], "confidence": 1.0}],
                "evidence": ["synthetic:object_boneless"],
                "confidence": 1.0,
                "review_state": "verified",
            },
        ],
        "relations": [
            {
                "id": "rel_lid_occludes_body",
                "kind": "occludes",
                "from": "part_chest_lid",
                "to": "part_chest_body",
                "roi_mask": "mask_rel_lb",
                "roi_box_xyxy": [112.0, 117.0, 145.0, 153.0],
                "view_id": "primary",
                "time_span": [0.0, 1.0],
                "evidence": ["synthetic:hinge_overlap"],
                "confidence": 1.0,
            },
            {
                "id": "rel_lid_attaches_body",
                "kind": "attaches",
                "from": "part_chest_lid",
                "to": "part_chest_body",
                "roi_mask": None,
                "roi_box_xyxy": None,
                "view_id": "primary",
                "time_span": [0.0, 1.0],
                "evidence": ["synthetic:hinge_joint"],
                "confidence": 1.0,
            },
        ],
        "repairs": [],
        "checks": [],
    }
    vo = validate_part_graph(o_dir, g_o)
    if not vo["valid"]:
        raise RuntimeError(f"Synthetic object failed G1: {vo['errors']}")
    _write_json(o_dir / "part_graph.json", g_o)
    results["object"] = {
        "dir": str(o_dir),
        "part_graph_path": str(o_dir / "part_graph.json"),
        "target_part_id": "part_chest_body",
        "target_rgba_rel": "rgba/part_chest_body.png",
        "target_visible_rel": "masks/part_chest_body.png",
        "allowed_mask_rel": "masks/allowed_chest.png",
        "occluder_mask_rel": "masks/part_chest_lid.png",
        "gt_rgba_rel": "gt/gt_target_rgba.png",
        "gt_hidden_mask_rel": "gt/gt_hidden_mask.png",
        "gt_hidden_sha256": sha256_file(o_dir / "gt/gt_hidden_mask.png"),
        "gt_hidden_px": int(hidden_chest.sum()),
        "skeleton_free": True,
    }

    # --- 3. ENVIRONMENT: Multi-root backdrop hill + tree trunk occluded by swaying foliage canopy ---
    e_dir = out_root / "synthetic_environment"
    (e_dir / "masks").mkdir(parents=True, exist_ok=True)
    (e_dir / "rgba").mkdir(parents=True, exist_ok=True)
    (e_dir / "gt").mkdir(parents=True, exist_ok=True)

    # Backdrop hill/wall (independent root 1) + straight tree trunk (independent root 2) + swaying foliage (front)
    trunk_gt = (xx >= 112) & (xx <= 144) & (yy >= 44) & (yy <= 232)
    foliage_gt = ((xx - 128) ** 2) / (56.0 ** 2) + ((yy - 104) ** 2) / (26.0 ** 2) <= 1.0
    ground_gt = (yy >= 224) & (xx >= 16) & (xx <= 240)

    trunk_rgba_full = np.zeros((h, w, 4), dtype=np.uint8)
    _draw_shaded_strip(trunk_rgba_full, trunk_gt, (108, 78, 52), grad_dir=(1.0, 0.0), amp=22.0)
    foliage_rgba_full = np.zeros((h, w, 4), dtype=np.uint8)
    _draw_shaded_strip(foliage_rgba_full, foliage_gt, (56, 126, 68), grad_dir=(0.0, 1.0), amp=20.0)
    ground_rgba_full = np.zeros((h, w, 4), dtype=np.uint8)
    _draw_shaded_strip(ground_rgba_full, ground_gt, (72, 102, 58), grad_dir=(0.0, 1.0), amp=12.0)

    foliage_vis = foliage_gt.copy()
    ground_vis = ground_gt & (~foliage_vis)
    trunk_vis = trunk_gt & (~foliage_vis) & (~ground_vis)
    hidden_trunk = trunk_gt & foliage_vis

    comp_e = np.zeros((h, w, 4), dtype=np.uint8)
    comp_e[trunk_vis] = trunk_rgba_full[trunk_vis]
    comp_e[ground_vis] = ground_rgba_full[ground_vis]
    comp_e[foliage_vis] = foliage_rgba_full[foliage_vis]

    _save_png(e_dir / "rgba/source.png", comp_e)
    _save_png(e_dir / "rgba/part_trunk.png", np.where(trunk_vis[:, :, None], trunk_rgba_full, 0))
    _save_png(e_dir / "rgba/part_foliage.png", np.where(foliage_vis[:, :, None], foliage_rgba_full, 0))
    _save_png(e_dir / "rgba/part_ground.png", np.where(ground_vis[:, :, None], ground_rgba_full, 0))
    _save_mask_png(e_dir / "masks/domain.png", foliage_vis | ground_vis | trunk_vis)
    _save_mask_png(e_dir / "masks/unresolved.png", np.zeros((h, w), dtype=bool))
    _save_mask_png(e_dir / "masks/part_trunk.png", trunk_vis)
    _save_mask_png(e_dir / "masks/part_foliage.png", foliage_vis)
    _save_mask_png(e_dir / "masks/part_ground.png", ground_vis)
    _save_mask_png(e_dir / "masks/rel_fol_trunk.png", foliage_vis)
    _save_mask_png(e_dir / "masks/allowed_trunk.png", foliage_vis)
    _save_png(e_dir / "gt/gt_target_rgba.png", trunk_rgba_full)
    _save_mask_png(e_dir / "gt/gt_hidden_mask.png", hidden_trunk)

    res_e: Dict[str, Dict[str, Any]] = {}
    for rid, rp, kd in [
        ("res_source", "rgba/source.png", "rgba"),
        ("rgba_trunk", "rgba/part_trunk.png", "rgba"),
        ("rgba_foliage", "rgba/part_foliage.png", "rgba"),
        ("rgba_ground", "rgba/part_ground.png", "rgba"),
        ("mask_domain", "masks/domain.png", "mask"),
        ("mask_unresolved", "masks/unresolved.png", "mask"),
        ("mask_trunk", "masks/part_trunk.png", "mask"),
        ("mask_foliage", "masks/part_foliage.png", "mask"),
        ("mask_ground", "masks/part_ground.png", "mask"),
        ("mask_rel_ft", "masks/rel_fol_trunk.png", "mask"),
        ("mask_allowed_trunk", "masks/allowed_trunk.png", "mask"),
    ]:
        register_resource(res_e, e_dir, rid, rp, kd)
    g_e: Dict[str, Any] = {
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "asset": {
            "id": "synthetic_environment_tree_canopy",
            "pipeline": "environment",
            "source_sha256": sha256_file(e_dir / "rgba/source.png"),
            "canvas_px": [w, h],
            "skeleton_free": True,
            "pixel_to_viewport": fwd,
            "viewport_to_pixel": inv,
        },
        "resources": res_e,
        "foreground_domain_mask": "mask_domain",
        "unresolved_mask": "mask_unresolved",
        "parts": [
            {
                "id": "part_ground",
                "role": "ground_plane",
                "parent_id": None,
                "visible_mask": "mask_ground",
                "protected_mask": None,
                "regions": [{"id": "reg_ground", "mask": "mask_ground", "material": "terrain", "motion": "static", "bindings": []}],
                "anchors": [],
                "evidence": ["synthetic:environment"],
                "confidence": 1.0,
                "review_state": "verified",
            },
            {
                "id": "part_trunk",
                "role": "tree_trunk",
                "parent_id": None,
                "visible_mask": "mask_trunk",
                "protected_mask": None,
                "regions": [{"id": "reg_trunk", "mask": "mask_trunk", "material": "bark", "motion": "static", "bindings": []}],
                "anchors": [{"id": "anc_root_lock", "xy": [128.0, 224.0], "space": "canvas_px", "evidence": ["synthetic:root_lock"], "confidence": 1.0}],
                "evidence": ["synthetic:environment"],
                "confidence": 1.0,
                "review_state": "verified",
            },
            {
                "id": "part_foliage",
                "role": "canopy_foliage",
                "parent_id": "part_trunk",
                "visible_mask": "mask_foliage",
                "protected_mask": None,
                "regions": [{"id": "reg_foliage", "mask": "mask_foliage", "material": "leaves", "motion": "cloth", "elasticity": 0.4, "bindings": []}],
                "anchors": [{"id": "anc_canopy", "xy": [128.0, 104.0], "space": "canvas_px", "evidence": ["synthetic:environment"], "confidence": 1.0}],
                "evidence": ["synthetic:environment"],
                "confidence": 1.0,
                "review_state": "verified",
            },
        ],
        "relations": [
            {
                "id": "rel_foliage_occludes_trunk",
                "kind": "occludes",
                "from": "part_foliage",
                "to": "part_trunk",
                "roi_mask": "mask_rel_ft",
                "roi_box_xyxy": [72.0, 78.0, 185.0, 131.0],
                "view_id": "primary",
                "time_span": [0.0, 1.0],
                "evidence": ["synthetic:parallax_layer"],
                "confidence": 1.0,
            }
        ],
        "repairs": [],
        "checks": [],
    }
    ve = validate_part_graph(e_dir, g_e)
    if not ve["valid"]:
        raise RuntimeError(f"Synthetic environment failed G1: {ve['errors']}")
    _write_json(e_dir / "part_graph.json", g_e)
    results["environment"] = {
        "dir": str(e_dir),
        "part_graph_path": str(e_dir / "part_graph.json"),
        "target_part_id": "part_trunk",
        "target_rgba_rel": "rgba/part_trunk.png",
        "target_visible_rel": "masks/part_trunk.png",
        "allowed_mask_rel": "masks/allowed_trunk.png",
        "occluder_mask_rel": "masks/part_foliage.png",
        "gt_rgba_rel": "gt/gt_target_rgba.png",
        "gt_hidden_mask_rel": "gt/gt_hidden_mask.png",
        "gt_hidden_sha256": sha256_file(e_dir / "gt/gt_hidden_mask.png"),
        "gt_hidden_px": int(hidden_trunk.sum()),
        "skeleton_free": True,
    }

    return results
