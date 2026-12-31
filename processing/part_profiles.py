"""M2-03C v1 · Universal Region Material & Deformation Profile Classifier and Blinded Evidence Pipeline.

Design principles (strictly aligned with `docs/architecture/M2_03C_ACCEPTANCE.md`):
- `classify_region(data)` is a pure, order-independent, two-axis rule engine (`material` & `motion` decided
  independently; missing or conflicting axis yields `"unknown"` + `state = "review"`, while preserving any
  well-founded conclusion on the other axis). NEVER mutates input, NEVER imports test fixtures.
- `extract_region_evidence_blinded(...)` operates ONLY on sanitized/anonymized data: `asset.id`, `part.id`,
  `part.role`, `part.evidence`, `region.id`, `region.material`, `region.motion`, resource filenames, and
  check/repair strings are stripped BEFORE extraction so no ID, filename, or hidden label can ever leak.
- Two separate execution modes:
  1. `preserve_approved`: verifies all 9 graphs on a read-only copy, keeps every manually approved
     `material`/`motion` intact in `protected_manual_values`, and attaches proposals without overwriting.
  2. `independent_blinded`: strips all labels/IDs/filenames, extracts physical/structural/kinematic evidence,
     runs `classify_region`, and verifies exact ID-rename & order-permutation invariance after inverse mapping.
- Uncalibrated material recognition on real images is NOT fabricated from color or screen position;
  `confidence` remains `None` (uncalibrated), and regions lacking calibrated signals enter `review`.
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from processing.m2_01_rig import ROOT, _load_rgba, _read_json, sha256_file
from processing.universal_part_graph import (
    PART_GRAPH_SCHEMA_VERSION,
    _load_mask_bool,
    validate_part_graph,
)

M2_03C_VERSION = "m2_03c_v1.0.1_fix1"
DEFAULT_SEED = 20261231
DEFAULT_FIX5_MANIFEST = ROOT / "runs/m2-03b/20261230-m2-03b-fix5/run_1/m2_03b_manifest.json"
DEFAULT_FIX5_INVENTORY = ROOT / "runs/review-m203b-fix5-481a/inputs.json"
DEFAULT_BENCHMARK_DIR = ROOT / "runs/auto/benchmark/geometry-e4597eea"

VALID_INPUT_MODES = ("verified_inventory", "custom_unverified")

VALID_PIPELINES = ("character", "creature", "object", "environment")
SCHEMA_MOTION_ENUM = ("rigid", "weighted", "chain", "cloth", "membrane", "static", "unknown")

# Independent Two-Axis Rule Tables (locked per `docs/architecture/M2_03C_ACCEPTANCE.md` item 4)
MATERIAL_RULES: Dict[str, str] = {
    "leather_grain": "leather",
    "metal_surface": "metal",
    "woven_folds": "fabric",
    "fur_surface": "fur",
    "thin_sheet": "membrane",
    "wood_grain": "wood",
    "soil_surface": "terrain",
}

MOTION_RULES: Dict[str, str] = {
    "flex_joint": "weighted",
    "rigid_span": "rigid",
    "hinge": "rigid",
    "free_panel": "cloth",
    "serial_anchors": "chain",
    "boundary_anchors": "membrane",
    "fixed_base": "static",
}

# Contact-phase constraint token (never votes for material or motion; retained in `used`!)
CONTACT_TOKENS = frozenset({"ground_contact"})

# Pre-locked extractor formulas, thresholds & units (recorded into `config_locked.json` before running!)
DEFAULT_M2_03C_CONFIG: Dict[str, Any] = {
    "version": M2_03C_VERSION,
    "seed": DEFAULT_SEED,
    "formulas_and_thresholds": {
        "ground_contact_bottom_margin_ratio": {
            "value": 0.02,
            "min_px": 4,
            "unit": "ratio_of_canvas_height",
            "formula": "(fg_y_max - region_y_max) <= max(min_px, ratio * canvas_h)",
        },
        "mesh_region_dilate_px": {
            "value": 4,
            "unit": "px",
            "formula": "Collect mesh vertices whose uv_px lies inside region mask dilated by radius_px",
        },
        "mesh_active_bone_weight_min": {
            "value": 0.05,
            "unit": "weight_ratio",
            "formula": "Bone is active in region if max(weight_in_region) > threshold",
        },
        "hinge_shared_anchor_max_dist_px": {
            "value": 2.0,
            "unit": "px",
            "formula": "||anchor_child_xy - anchor_parent_xy||_2 <= threshold on an `attaches` relation",
        },
        "cantilevered_chain_min_elongation": {
            "value": 2.2,
            "unit": "pca_eigenvalue_sqrt_ratio",
            "formula": "sqrt(lambda_1 / lambda_2) >= threshold on non-ground leaf child with end-mounted anchor",
        },
        "cantilevered_anchor_end_margin": {
            "value": 0.30,
            "unit": "normalized_bbox_fraction",
            "formula": "min(rx, 1-rx) <= threshold or min(ry, 1-ry) <= threshold (anchor at extreme root end)",
        },
        "protected_rigid_span_min_elongation": {
            "value": 2.2,
            "unit": "pca_eigenvalue_sqrt_ratio",
            "formula": "has_protected_mask and elongation >= 2.2 and sobel_grad_mean >= 135.0",
        },
        "protected_rigid_span_min_grad": {
            "value": 135.0,
            "unit": "sobel_gradient_magnitude_u8",
            "formula": "mean(sqrt(gx^2 + gy^2)) on eroded interior >= threshold",
        },
        "drapery_vertical_fold_min_anisotropy": {
            "value": 1.55,
            "unit": "ratio_abs_gx_over_abs_gy",
            "formula": "mean(|gx|) / (mean(|gy|) + 1e-3) >= threshold (vertical pleat/fold gradient dominance)",
        },
        "drapery_panel_min_area_ratio": {
            "value": 0.08,
            "unit": "ratio_of_foreground_area",
            "formula": "region_area / total_foreground_area >= threshold",
        },
        "drapery_panel_max_fill_ratio": {
            "value": 0.65,
            "unit": "area_over_bbox_area",
            "formula": "region_area / (bbox_w * bbox_h) <= threshold",
        },
        "drapery_panel_min_grad": {
            "value": 75.0,
            "unit": "sobel_gradient_magnitude_u8",
            "formula": "mean(sqrt(gx^2 + gy^2)) on eroded interior >= threshold",
        },
        "static_grounded_base_min_fill": {
            "value": 0.80,
            "unit": "area_over_bbox_area",
            "formula": "grounded root part with fill >= threshold (solid base or unanchored ground plane)",
        },
        "environment_bottom_anchor_min_ry": {
            "value": 0.90,
            "unit": "normalized_bbox_y",
            "formula": "(anchor_y - bbox_y_min) / bbox_h >= threshold (root-locked environment trunk)",
        },
        "material_image_recognition_calibrated": {
            "value": False,
            "unit": "boolean",
            "formula": "No independent calibrated real-image material ground truth in v1 -> emit unknown/review rather than guessing from color or position",
        },
    },
}


# ---------------------------------------------------------------------------
# 1. Pure Two-Axis Rule Classifier (`classify_region`) — C02 Contract
# ---------------------------------------------------------------------------


def classify_region(data: Dict[str, Any]) -> Dict[str, Any]:
    """Classify a single region's `(material, motion, state)` purely from `data = {'pipeline', 'evidence'}`.

    Guarantees:
    - Never mutates `data`.
    - Strictly invariant to the ordering (and duplication) of `data['evidence']`.
    - Independent material and motion axes: missing or conflicting cues set ONLY that axis to `"unknown"`
      and set `state = "review"`, while retaining any unambiguous decision on the other axis.
    - `motion` is guaranteed to belong to `SCHEMA_MOTION_ENUM`.
    - `used` contains every examined evidence string (including conflicting cues and `ground_contact`).
    - `reason` is non-empty, deterministic, and identical under any permutation of `evidence`.
    """
    if not isinstance(data, dict):
        raise TypeError("classify_region expects a dict with 'pipeline' and 'evidence'.")
    pipeline = str(data.get("pipeline", "unknown"))
    raw_ev = data.get("evidence")
    if not isinstance(raw_ev, (list, tuple)):
        raise TypeError("classify_region expects 'evidence' to be a list of strings.")

    # Deduplicate & sort strictly so every downstream field (`used`, `material`, `motion`, `reason`) is order-invariant
    used = sorted({str(tok) for tok in raw_ev})

    mat_cues = [tok for tok in used if tok in MATERIAL_RULES]
    mot_cues = [tok for tok in used if tok in MOTION_RULES]
    contact_cues = [tok for tok in used if tok in CONTACT_TOKENS]
    other_cues = [tok for tok in used if tok not in MATERIAL_RULES and tok not in MOTION_RULES and tok not in CONTACT_TOKENS]

    mat_candidates = sorted({MATERIAL_RULES[tok] for tok in mat_cues})
    mot_candidates = sorted({MOTION_RULES[tok] for tok in mot_cues})

    reason_parts: List[str] = [f"pipeline={pipeline}"]

    if len(mat_candidates) == 1:
        material = mat_candidates[0]
        reason_parts.append(f"material={material}[{','.join(mat_cues)}]")
    elif len(mat_candidates) == 0:
        material = "unknown"
        reason_parts.append("material=unknown[missing]")
    else:
        material = "unknown"
        reason_parts.append(f"material=unknown[conflict:{','.join(mat_cues)}]")

    if len(mot_candidates) == 1:
        motion = mot_candidates[0]
        reason_parts.append(f"motion={motion}[{','.join(mot_cues)}]")
    elif len(mot_candidates) == 0:
        motion = "unknown"
        reason_parts.append("motion=unknown[missing]")
    else:
        motion = "unknown"
        reason_parts.append(f"motion=unknown[conflict:{','.join(mot_cues)}]")

    if contact_cues:
        reason_parts.append(f"phase_constraint=[{','.join(contact_cues)}]")
    if other_cues:
        reason_parts.append(f"aux=[{','.join(other_cues)}]")

    if motion not in SCHEMA_MOTION_ENUM:
        motion = "unknown"

    state = "auto" if (material != "unknown" and motion != "unknown") else "review"
    reason_parts.append(f"state={state}")

    return {
        "material": material,
        "motion": motion,
        "state": state,
        "used": used,
        "reason": "; ".join(reason_parts),
    }


# ---------------------------------------------------------------------------
# 2. Blinded Sanitization & Pure Structural/Kinematic/Geometric Evidence Extraction
# ---------------------------------------------------------------------------


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def _sha256_json(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _load_anonymized_rig_context(bundle_dir: Optional[Path]) -> Optional[Dict[str, Any]]:
    """Load `rig_spec.json` & `meshes.json` with ALL bone/mesh IDs anonymized to opaque tokens (`b_0`, `m_0`, ...).

    Matches regions to meshes strictly via pixel mask overlap (NEVER by mesh/part/texture filename!).
    """
    if bundle_dir is None:
        return None
    rig_p = bundle_dir / "rig_spec.json"
    mesh_p = bundle_dir / "meshes.json"
    if not rig_p.is_file() or not mesh_p.is_file():
        return None
    rig = _read_json(rig_p)
    meshes_doc = _read_json(mesh_p)
    meshes_map = meshes_doc.get("meshes") or {}
    bones_list = rig.get("bones") or []

    # Build opaque bone topology map (child count per bone, keyed by opaque bone token)
    raw_bone_ids = sorted(str(b["id"]) for b in bones_list)
    bone_to_anon = {bid: f"b_{idx}" for idx, bid in enumerate(raw_bone_ids)}
    bone_child_count = {
        bone_to_anon[str(b["id"])]: len(b.get("children") or [])
        for b in bones_list
    }

    anon_meshes: List[Dict[str, Any]] = []
    for mid in sorted(meshes_map.keys()):
        md = meshes_map[mid]
        if md.get("is_patch"):
            continue
        tex_p = bundle_dir / str(md["texture"])
        if not tex_p.is_file():
            continue
        rgba = _load_rgba(tex_p)
        alpha_mask = rgba[:, :, 3] > 0
        uv_px = np.asarray(md["uv_px"], dtype=np.float64)
        raw_bw = md.get("bone_weights") or {}
        anon_bw: Dict[str, np.ndarray] = {}
        for bk, arr in raw_bw.items():
            ab = bone_to_anon.get(str(bk), f"b_ext_{len(anon_bw)}")
            anon_bw[ab] = np.asarray(arr, dtype=np.float64)
        anon_meshes.append({
            "alpha_mask": alpha_mask,
            "uv_px": uv_px,
            "bone_weights": anon_bw,
        })

    canvas_px = None
    if anon_meshes:
        mh, mw = anon_meshes[0]["alpha_mask"].shape
        canvas_px = (int(mw), int(mh))

    return {
        "canvas_px": canvas_px,
        "bone_to_anon": bone_to_anon,
        "bone_child_count": bone_child_count,
        "meshes": anon_meshes,
    }


def _graph_matches_rig_context(graph_dir: Path, graph: Dict[str, Any], rig_ctx: Optional[Dict[str, Any]]) -> bool:
    """Attach anonymized rig context strictly by canvas size, bone-binding linkage, and mask overlap (NEVER by ID)."""
    if rig_ctx is None:
        return False
    rig_canvas = rig_ctx.get("canvas_px")
    g_canvas = graph.get("asset", {}).get("canvas_px")
    if not rig_canvas or not isinstance(g_canvas, list) or len(g_canvas) != 2:
        return False
    if (int(g_canvas[0]), int(g_canvas[1])) != tuple(rig_canvas):
        return False

    known_bones = set((rig_ctx.get("bone_to_anon") or {}).keys())
    has_matching_binding = False
    for p in graph.get("parts") or []:
        for reg in p.get("regions") or []:
            for b in reg.get("bindings") or []:
                if isinstance(b, dict) and isinstance(b.get("weights"), dict):
                    if any(str(bk) in known_bones for bk in b["weights"].keys()):
                        has_matching_binding = True
                        break
            if has_matching_binding:
                break
        if has_matching_binding:
            break
    if not has_matching_binding:
        return False

    # Confirm geometric correspondence via mask overlap against anonymized meshes
    resources = graph.get("resources") or {}
    meshes = rig_ctx.get("meshes") or []
    for p in graph.get("parts") or []:
        vm_id = p.get("visible_mask")
        if not vm_id or vm_id not in resources:
            continue
        vm = _load_mask_bool(graph_dir / resources[vm_id]["path"])
        if not vm.any():
            continue
        for md in meshes:
            am = md["alpha_mask"]
            if am.shape != vm.shape:
                continue
            inter = int((am & vm).sum())
            union = max(1, int((am | vm).sum()))
            if (inter / union) >= 0.85:
                return True
    return False


def build_blinded_graph_payload(
    graph_dir: Path,
    graph: Dict[str, Any],
    *,
    rig_ctx: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], Dict[Tuple[str, str], Tuple[str, str]]]:
    """Strip ALL IDs, roles, filenames, hidden material/motion labels, part/relation evidence, repairs, and checks!

    Returns `(blinded_payload, anon_to_orig_key_map)` where `blinded_payload` contains ONLY:
    - `pipeline` (`character` / `creature` / `object` / `environment`)
    - `canvas_px`
    - Anonymized `parts` (`pid_k`), `regions` (`rid_k`), pre-loaded boolean masks & RGBA numpy arrays,
      anonymized `parent_pid`, anonymized numeric `anchors` (`xy` only!), anonymized `bindings` (count &
      anonymized bone keys only!), and anonymized structural `relations` (`kind`, `from_pid`, `to_pid`).
    """
    resources = graph["resources"]
    canvas_w, canvas_h = int(graph["asset"]["canvas_px"][0]), int(graph["asset"]["canvas_px"][1])

    # Load all RGBA resources by their mask overlap/association WITHOUT exposing filenames to extractor!
    rgba_cache: Dict[str, np.ndarray] = {}
    for rk, rdoc in resources.items():
        if rdoc.get("kind") == "rgba":
            rgba_cache[rk] = _load_rgba(graph_dir / rdoc["path"])

    # Assign opaque anonymized IDs purely by canonical geometric/list index (never leaking original names!)
    part_id_to_anon: Dict[str, str] = {}
    for pi, p in enumerate(graph["parts"]):
        part_id_to_anon[str(p["id"])] = f"anon_p_{pi:03d}"

    bone_to_anon = dict((rig_ctx or {}).get("bone_to_anon") or {})
    ext_bone_counter = 0

    def _anon_bone(raw_b: str) -> str:
        nonlocal ext_bone_counter
        if raw_b not in bone_to_anon:
            bone_to_anon[raw_b] = f"anon_b_{ext_bone_counter:03d}"
            ext_bone_counter += 1
        return bone_to_anon[raw_b]

    anon_to_orig: Dict[Tuple[str, str], Tuple[str, str]] = {}
    blinded_parts: List[Dict[str, Any]] = []

    for pi, p in enumerate(graph["parts"]):
        orig_pid = str(p["id"])
        apid = part_id_to_anon[orig_pid]
        vis_mask = _load_mask_bool(graph_dir / resources[p["visible_mask"]]["path"]) if p.get("visible_mask") else np.zeros((canvas_h, canvas_w), dtype=bool)
        prot_mask = _load_mask_bool(graph_dir / resources[p["protected_mask"]]["path"]) if p.get("protected_mask") else None

        # Find best RGBA array for this part purely via opaque alpha overlap with `vis_mask` (NEVER via part role/filename!)
        best_rgba: Optional[np.ndarray] = None
        best_score = -1.0
        vis_sum = max(1, int(vis_mask.sum()))
        for rk in sorted(rgba_cache.keys()):
            arr = rgba_cache[rk]
            if arr.shape[:2] != vis_mask.shape:
                continue
            a_mask = arr[:, :, 3] > 0
            inter = int((a_mask & vis_mask).sum())
            union = max(1, int((a_mask | vis_mask).sum()))
            # Prefer exact layer RGBA (high IoU) over whole-canvas source RGBA (lower IoU)
            iou = inter / union
            cov = inter / vis_sum
            score = cov + iou
            if score > best_score and inter > 0:
                best_score = score
                best_rgba = arr

        # Anonymize anchors: keep numeric `xy` ONLY (drop anchor `id` & `evidence`!)
        anon_anchors: List[Tuple[float, float]] = []
        for a in p.get("anchors") or []:
            xy = a.get("xy")
            if isinstance(xy, list) and len(xy) == 2:
                anon_anchors.append((float(xy[0]), float(xy[1])))

        # Anonymize regions: drop `id`, `material`, `motion`, keep ONLY binary mask + anonymized bindings!
        blinded_regions: List[Dict[str, Any]] = []
        for ri, reg in enumerate(p.get("regions") or []):
            orig_rid = str(reg["id"])
            arid = f"anon_r_{pi:03d}_{ri:02d}"
            anon_to_orig[(apid, arid)] = (orig_pid, orig_rid)
            rmask = _load_mask_bool(graph_dir / resources[reg["mask"]]["path"]) if reg.get("mask") else vis_mask.copy()

            anon_bindings: List[Dict[str, float]] = []
            for b in reg.get("bindings") or []:
                if isinstance(b, dict) and isinstance(b.get("weights"), dict):
                    anon_bindings.append({_anon_bone(str(bk)): float(wv) for bk, wv in b["weights"].items()})

            blinded_regions.append({
                "arid": arid,
                "mask": rmask,
                "bindings": anon_bindings,
            })

        blinded_parts.append({
            "apid": apid,
            "parent_apid": part_id_to_anon.get(str(p["parent_id"])) if p.get("parent_id") else None,
            "visible_mask": vis_mask,
            "has_protected_mask": bool(prot_mask is not None and prot_mask.any()),
            "anchors_xy": anon_anchors,
            "rgba": best_rgba,
            "regions": blinded_regions,
        })

    # Anonymize structural relations: keep ONLY `(kind, from_apid, to_apid)` (drop `id` & `evidence`!)
    blinded_relations: List[Dict[str, str]] = []
    for rl in graph.get("relations") or []:
        f_a = part_id_to_anon.get(str(rl.get("from", "")))
        t_a = part_id_to_anon.get(str(rl.get("to", "")))
        if f_a and t_a:
            blinded_relations.append({
                "kind": str(rl.get("kind", "unknown")),
                "from_apid": f_a,
                "to_apid": t_a,
            })

    payload = {
        "pipeline": str(graph["asset"]["pipeline"]),
        "canvas_px": (canvas_w, canvas_h),
        "parts": blinded_parts,
        "relations": blinded_relations,
        "rig_ctx": rig_ctx,
    }
    return payload, anon_to_orig


def extract_region_evidence_blinded(
    blinded_payload: Dict[str, Any],
    *,
    config: Dict[str, Any] = DEFAULT_M2_03C_CONFIG,
) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """Extract grounded physical/kinematic/topological/geometric evidence for every region in `blinded_payload`.

    STRICTLY order-independent & ID-free: relies ONLY on binary masks, RGBA Sobel gradients, anchor geometry,
    parent/child relation graph topology, and mask-matched anonymized mesh bone weights!
    """
    th = config["formulas_and_thresholds"]
    pipeline = blinded_payload["pipeline"]
    canvas_w, canvas_h = blinded_payload["canvas_px"]
    parts = blinded_payload["parts"]
    relations = blinded_payload["relations"]
    rig_ctx = blinded_payload.get("rig_ctx")

    # Precompute global foreground stats & part topology maps (order-independent!)
    part_by_apid = {p["apid"]: p for p in parts}
    children_by_apid: Dict[str, List[str]] = {p["apid"]: [] for p in parts}
    fg_y_max = 0
    fg_total_area = 0
    for p in parts:
        if p["parent_apid"] and p["parent_apid"] in children_by_apid:
            children_by_apid[p["parent_apid"]].append(p["apid"])
        ys, _ = np.where(p["visible_mask"])
        if ys.size:
            fg_y_max = max(fg_y_max, int(ys.max()))
            fg_total_area += int(ys.size)
    fg_total_area = max(1, fg_total_area)

    # Precompute relation counts per part (order-independent sets)
    attaches_parents: Dict[str, set[str]] = {p["apid"]: set() for p in parts}
    attaches_children: Dict[str, set[str]] = {p["apid"]: set() for p in parts}
    occludes_targets: Dict[str, set[str]] = {p["apid"]: set() for p in parts}
    occluded_by_sources: Dict[str, set[str]] = {p["apid"]: set() for p in parts}
    contact_peers: Dict[str, set[str]] = {p["apid"]: set() for p in parts}
    for rl in relations:
        k, fa, ta = rl["kind"], rl["from_apid"], rl["to_apid"]
        if k == "attaches":
            attaches_parents[fa].add(ta)
            attaches_children[ta].add(fa)
        elif k == "occludes":
            occludes_targets[fa].add(ta)
            occluded_by_sources[ta].add(fa)
        elif k == "contact":
            contact_peers[fa].add(ta)
            contact_peers[ta].add(fa)

    bot_margin = max(
        int(th["ground_contact_bottom_margin_ratio"]["min_px"]),
        int(float(th["ground_contact_bottom_margin_ratio"]["value"]) * canvas_h),
    )
    dil_r = int(th["mesh_region_dilate_px"]["value"])
    k_dil = np.ones((2 * dil_r + 1, 2 * dil_r + 1), np.uint8)
    w_min = float(th["mesh_active_bone_weight_min"]["value"])
    hinge_tol = float(th["hinge_shared_anchor_max_dist_px"]["value"])

    results: Dict[Tuple[str, str], Dict[str, Any]] = {}

    for p in parts:
        apid = p["apid"]
        n_reg_sib = len(p["regions"])
        is_leaf_part = len(children_by_apid[apid]) == 0
        has_parent = p["parent_apid"] is not None
        parent_anchors = part_by_apid[p["parent_apid"]]["anchors_xy"] if has_parent and p["parent_apid"] in part_by_apid else []
        rgba = p["rgba"]

        # Check shared-anchor coincidence with parent on an `attaches` relation (geometric hinge!)
        shared_hinge_dist: Optional[float] = None
        if has_parent and p["parent_apid"] in attaches_parents[apid] and p["anchors_xy"] and parent_anchors:
            min_d = min(
                float(np.hypot(ax - px, ay - py))
                for ax, ay in p["anchors_xy"]
                for px, py in parent_anchors
            )
            shared_hinge_dist = round(min_d, 4)

        for reg in p["regions"]:
            arid = reg["arid"]
            rm = reg["mask"]
            ys, xs = np.where(rm)
            ev_items: List[Dict[str, Any]] = []

            if ys.size == 0:
                results[(apid, arid)] = {"evidence_tokens": [], "evidence_items": [], "metrics": {"area_px": 0}}
                continue

            h, w = rm.shape
            area = int(ys.size)
            bw = int(xs.max() - xs.min() + 1)
            bh = int(ys.max() - ys.min() + 1)
            fill_ratio = float(area / max(1, bw * bh))
            area_ratio = float(area / fg_total_area)
            touch_bot = (fg_y_max - int(ys.max())) <= bot_margin

            # PCA elongation (order-independent eigenvalues of covariance matrix)
            if area > 2:
                pts = np.stack([xs.astype(np.float64), ys.astype(np.float64)], axis=1)
                cov = np.cov(pts.T)
                evals = np.sort(np.linalg.eigvalsh(cov))[::-1]
                elong = float(np.sqrt(max(evals[0], 1e-6) / max(evals[1], 1e-6)))
            else:
                elong = 1.0

            # Surface Sobel gradient magnitude & vertical-fold anisotropy (purely from pixels inside eroded mask!)
            grad_mean = 0.0
            aniso = 0.0
            if rgba is not None and rgba.shape[:2] == rm.shape:
                bgr = rgba[:, :, :3][:, :, ::-1]  # RGBA -> BGR for cvtColor
                gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
                gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
                gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
                gmag = np.sqrt(gx * gx + gy * gy)
                er = cv2.erode(rm.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
                sel = er if int(er.sum()) >= 20 else rm
                grad_mean = float(gmag[sel].mean())
                aniso = float(np.abs(gx[sel]).mean() / (np.abs(gy[sel]).mean() + 1e-3))

            # Anchor normalized positions relative to region bbox
            anc_rel = [
                ((ax - float(xs.min())) / max(1.0, float(bw)), (ay - float(ys.min())) / max(1.0, float(bh)))
                for ax, ay in p["anchors_xy"]
            ]

            def _add(token: str, source: str, metric: str, value: Any, threshold: Any, unit: str) -> None:
                ev_items.append({
                    "token": token,
                    "source": source,
                    "metric": metric,
                    "value": value,
                    "threshold": threshold,
                    "unit": unit,
                })

            # 1. Ground-contact phase cue (NEVER votes for material/motion by itself!)
            if touch_bot and (pipeline in ("character", "creature") or n_reg_sib >= 2):
                _add(
                    "ground_contact",
                    "geometry:foreground_bottom_contact_band",
                    "dist_to_fg_bottom_px",
                    int(fg_y_max - int(ys.max())),
                    bot_margin,
                    "px",
                )

            # 2. Kinematic mesh-weight cues (for assets with a validated rig bundle, matched ONLY by mask overlap!)
            matched_rig = False
            if rig_ctx is not None and rig_ctx.get("meshes"):
                best_m = None
                best_ov = 0.0
                for md in rig_ctx["meshes"]:
                    mm = md["alpha_mask"]
                    if mm.shape != rm.shape:
                        continue
                    ov = float((rm & mm).sum()) / max(1, area)
                    if ov > best_ov:
                        best_ov, best_m = ov, md
                if best_m is not None and best_ov >= 0.85:
                    matched_rig = True
                    uv = best_m["uv_px"]
                    bw_map = best_m["bone_weights"]
                    rm_d = cv2.dilate(rm.astype(np.uint8), k_dil) > 0
                    vx = np.clip(np.rint(uv[:, 0]).astype(int), 0, w - 1)
                    vy = np.clip(np.rint(uv[:, 1]).astype(int), 0, h - 1)
                    in_v = rm_d[vy, vx]
                    if not in_v.any():
                        in_v = np.ones(len(uv), dtype=bool)
                    active_bones = [bk for bk, arr in bw_map.items() if float(arr[in_v].max()) > w_min]
                    dom_bone = max(bw_map.keys(), key=lambda bk: float(bw_map[bk][in_v].sum())) if bw_map else None
                    dom_children = rig_ctx["bone_child_count"].get(dom_bone, 0) if dom_bone else 0
                    dom_is_leaf = (dom_children == 0)

                    # Multi-region part (e.g., upper cuff vs lower sole of boot): distinguish via explicit region bindings + bone hierarchy!
                    if n_reg_sib >= 2 and reg["bindings"]:
                        bind_keys = len(reg["bindings"][0])
                        if bind_keys >= 2 or not dom_is_leaf:
                            _add(
                                "flex_joint",
                                "kinematic:multi_region_parent_bone_coupling",
                                "region_binding_bone_count_and_parent_children",
                                {"binding_bones": bind_keys, "dom_bone_children": dom_children},
                                ">=2_bones_or_non_leaf",
                                "count",
                            )
                        else:
                            _add(
                                "rigid_span",
                                "kinematic:multi_region_single_bone_rigid_base",
                                "region_binding_bone_count_and_leaf",
                                {"binding_bones": bind_keys, "dom_bone_children": dom_children},
                                "1_bone_leaf",
                                "count",
                            )
                    else:
                        # Single-region rigged part:
                        # Free-hanging drapery panel = leaf bone + multi-part occlusion (>=2) + vertical folds + not ground!
                        occ_deg = len(occludes_targets[apid]) + len(occluded_by_sources[apid])
                        if (
                            dom_is_leaf
                            and not touch_bot
                            and not p["has_protected_mask"]
                            and occ_deg >= 2
                            and aniso >= float(th["drapery_vertical_fold_min_anisotropy"]["value"])
                        ):
                            _add(
                                "free_panel",
                                "topology_and_image:leaf_drapery_multi_occlusion_vertical_folds",
                                "occlusion_degree_and_fold_anisotropy",
                                {"occ_degree": occ_deg, "anisotropy": round(aniso, 3)},
                                {"min_occ_degree": 2, "min_anisotropy": th["drapery_vertical_fold_min_anisotropy"]["value"]},
                                "count_and_ratio",
                            )
                        elif len(active_bones) >= 2 and not dom_is_leaf:
                            _add(
                                "flex_joint",
                                "kinematic:mesh_multi_bone_skinning",
                                "active_bones_in_region",
                                len(active_bones),
                                2,
                                "bones",
                            )
                        elif len(active_bones) == 1:
                            _add(
                                "rigid_span",
                                "kinematic:mesh_single_bone_rigid_attachment",
                                "active_bones_in_region",
                                len(active_bones),
                                1,
                                "bones",
                            )

            # 3. Non-rigged structural, topological & geometric motion cues (universal across all 4 pipelines!)
            if not matched_rig:
                # 3a. Shared-pivot hinge on explicit `attaches` relation (e.g., boneless chest lid!)
                if shared_hinge_dist is not None and shared_hinge_dist <= hinge_tol:
                    _add(
                        "hinge",
                        "topology:shared_pivot_attaches_relation",
                        "anchor_pair_dist_px",
                        shared_hinge_dist,
                        hinge_tol,
                        "px",
                    )

                # 3b. Grounded solid static base (`environment` ground/trunk OR `object` container base with attached child!)
                elif pipeline == "environment" and not has_parent:
                    if not p["anchors_xy"] and touch_bot and fill_ratio >= float(th["static_grounded_base_min_fill"]["value"]):
                        _add(
                            "fixed_base",
                            "geometry:unanchored_grounded_environment_base",
                            "fill_ratio_and_ground_contact",
                            round(fill_ratio, 3),
                            th["static_grounded_base_min_fill"]["value"],
                            "ratio",
                        )
                    elif anc_rel and any(ry >= float(th["environment_bottom_anchor_min_ry"]["value"]) for _, ry in anc_rel):
                        max_ry = max(ry for _, ry in anc_rel)
                        _add(
                            "fixed_base",
                            "topology:bottom_anchored_environment_root",
                            "anchor_norm_y",
                            round(max_ry, 3),
                            th["environment_bottom_anchor_min_ry"]["value"],
                            "norm_y",
                        )

                elif (
                    pipeline == "object"
                    and not has_parent
                    and len(attaches_children[apid]) >= 1
                    and touch_bot
                    and fill_ratio >= float(th["static_grounded_base_min_fill"]["value"])
                ):
                    _add(
                        "fixed_base",
                        "topology:grounded_root_container_base",
                        "fill_ratio_and_attached_children",
                        {"fill_ratio": round(fill_ratio, 3), "attached_children": len(attaches_children[apid])},
                        th["static_grounded_base_min_fill"]["value"],
                        "ratio",
                    )

                # 3c. Suspended environment canopy (non-ground leaf child occluding its root parent)
                elif pipeline == "environment" and has_parent and is_leaf_part and not touch_bot and (p["parent_apid"] in occludes_targets[apid]):
                    _add(
                        "free_panel",
                        "topology:suspended_environment_canopy",
                        "child_occludes_root_non_ground",
                        True,
                        True,
                        "boolean",
                    )

                # 3d. Creature cantilevered elongated child appendage (e.g., tail) vs grounded contact limb!
                elif pipeline == "creature" and has_parent and is_leaf_part:
                    end_margin = float(th["cantilevered_anchor_end_margin"]["value"])
                    end_mounted = bool(anc_rel) and any(
                        min(rx, 1.0 - rx) <= end_margin or min(ry, 1.0 - ry) <= end_margin
                        for rx, ry in anc_rel
                    )
                    if not touch_bot and elong >= float(th["cantilevered_chain_min_elongation"]["value"]) and end_mounted:
                        _add(
                            "serial_anchors",
                            "topology:cantilevered_elongated_child_appendage",
                            "elongation_and_end_anchor",
                            round(elong, 3),
                            th["cantilevered_chain_min_elongation"]["value"],
                            "pca_ratio",
                        )
                    elif touch_bot and len(contact_peers[apid]) >= 1:
                        _add(
                            "flex_joint",
                            "topology:grounded_contact_limb",
                            "contact_peers_and_ground",
                            len(contact_peers[apid]),
                            1,
                            "relations",
                        )

                # 3e. Character 2D-only benchmark parts (no rig): protected elongated rigid accessories vs vertical-fold drapery panels
                elif pipeline == "character":
                    if (
                        p["has_protected_mask"]
                        and elong >= float(th["protected_rigid_span_min_elongation"]["value"])
                        and grad_mean >= float(th["protected_rigid_span_min_grad"]["value"])
                    ):
                        _add(
                            "rigid_span",
                            "geometry:protected_elongated_rigid_span",
                            "elongation_and_gradient",
                            {"elongation": round(elong, 3), "grad_mean": round(grad_mean, 2)},
                            {
                                "min_elongation": th["protected_rigid_span_min_elongation"]["value"],
                                "min_grad": th["protected_rigid_span_min_grad"]["value"],
                            },
                            "pca_ratio_and_sobel",
                        )
                    elif (
                        not p["has_protected_mask"]
                        and area_ratio >= float(th["drapery_panel_min_area_ratio"]["value"])
                        and fill_ratio <= float(th["drapery_panel_max_fill_ratio"]["value"])
                        and aniso >= float(th["drapery_vertical_fold_min_anisotropy"]["value"])
                        and grad_mean >= float(th["drapery_panel_min_grad"]["value"])
                        and (not touch_bot or area_ratio >= 0.25)
                    ):
                        _add(
                            "free_panel",
                            "image_and_geometry:large_vertical_fold_drapery_panel",
                            "area_ratio_fill_anisotropy_grad",
                            {
                                "area_ratio": round(area_ratio, 3),
                                "fill_ratio": round(fill_ratio, 3),
                                "anisotropy": round(aniso, 3),
                                "grad_mean": round(grad_mean, 2),
                            },
                            {
                                "min_area_ratio": th["drapery_panel_min_area_ratio"]["value"],
                                "max_fill_ratio": th["drapery_panel_max_fill_ratio"]["value"],
                                "min_anisotropy": th["drapery_vertical_fold_min_anisotropy"]["value"],
                                "min_grad": th["drapery_panel_min_grad"]["value"],
                            },
                            "ratio_and_sobel",
                        )

            tokens = sorted({it["token"] for it in ev_items})
            ev_items_sorted = sorted(ev_items, key=lambda x: (x["token"], x["source"]))
            results[(apid, arid)] = {
                "evidence_tokens": tokens,
                "evidence_items": ev_items_sorted,
                "metrics": {
                    "area_px": area,
                    "area_ratio": round(area_ratio, 4),
                    "fill_ratio": round(fill_ratio, 4),
                    "elongation": round(elong, 3),
                    "grad_mean": round(grad_mean, 2),
                    "fold_anisotropy": round(aniso, 3),
                    "touch_bottom": touch_bot,
                    "matched_rig_mesh": matched_rig,
                },
            }

    return results


# ---------------------------------------------------------------------------
# 3. ID-Rename & Order-Permutation Invariance Verifier (C03)
# ---------------------------------------------------------------------------


def verify_blinded_id_and_order_invariance(
    graph_dir: Path,
    graph: Dict[str, Any],
    *,
    rig_ctx: Optional[Dict[str, Any]] = None,
    config: Dict[str, Any] = DEFAULT_M2_03C_CONFIG,
) -> Dict[str, Any]:
    """Rename ALL part/region/anchor/relation IDs, reverse `parts`/`relations`/`regions` order,
    re-run blinded extraction + `classify_region`, inverse-map back, and assert ZERO decision differences!"""
    # Run on original graph (blinded)
    pl_orig, map_orig = build_blinded_graph_payload(graph_dir, graph, rig_ctx=rig_ctx)
    ev_orig = extract_region_evidence_blinded(pl_orig, config=config)
    dec_orig: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for ak, info in ev_orig.items():
        orig_key = map_orig[ak]
        dec_orig[orig_key] = classify_region({"pipeline": pl_orig["pipeline"], "evidence": info["evidence_tokens"]})

    # Construct renamed + reversed copy (with poisoned material/motion/role/evidence to prove anti-leakage too!)
    perm = copy.deepcopy(graph)
    pid_map: Dict[str, str] = {}
    rid_map: Dict[Tuple[str, str], str] = {}
    inv_pid: Dict[str, str] = {}
    inv_rid: Dict[Tuple[str, str], Tuple[str, str]] = {}

    for i, p in enumerate(perm["parts"]):
        old_p = str(p["id"])
        new_p = f"z_ren_part_{900 - i:03d}"
        pid_map[old_p] = new_p
        inv_pid[new_p] = old_p
        p["id"] = new_p
        p["role"] = f"poisoned_role_{i}"
        p["evidence"] = [f"poisoned:evidence_{i}"]
        for j, reg in enumerate(p.get("regions") or []):
            old_r = str(reg["id"])
            new_r = f"z_ren_reg_{900 - i:03d}_{50 - j:02d}"
            rid_map[(old_p, old_r)] = new_r
            inv_rid[(new_p, new_r)] = (old_p, old_r)
            reg["id"] = new_r
            # Poison hidden labels with opposite/wrong values to prove blinded mode NEVER reads them!
            reg["material"] = "metal" if reg.get("material") != "metal" else "wood"
            reg["motion"] = "static" if reg.get("motion") != "static" else "chain"
        p["regions"] = list(reversed(p.get("regions") or []))
        for k, anc in enumerate(p.get("anchors") or []):
            anc["id"] = f"z_ren_anc_{i}_{k}"
            anc["evidence"] = ["poisoned:anchor"]

    for p in perm["parts"]:
        if p.get("parent_id"):
            p["parent_id"] = pid_map[str(p["parent_id"])]
    perm["parts"] = list(reversed(perm["parts"]))

    for k, rl in enumerate(perm.get("relations") or []):
        rl["id"] = f"z_ren_rel_{900 - k:03d}"
        rl["from"] = pid_map[str(rl["from"])]
        rl["to"] = pid_map[str(rl["to"])]
        rl["evidence"] = ["poisoned:relation"]
    perm["relations"] = list(reversed(perm.get("relations") or []))
    perm["asset"]["id"] = "poisoned_asset_id_xyz"

    # Run blinded extraction + classifier on renamed/reversed/poisoned graph
    pl_perm, map_perm = build_blinded_graph_payload(graph_dir, perm, rig_ctx=rig_ctx)
    ev_perm = extract_region_evidence_blinded(pl_perm, config=config)
    dec_perm: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for ak, info in ev_perm.items():
        perm_key = map_perm[ak]
        orig_key = inv_rid[perm_key]
        dec_perm[orig_key] = classify_region({"pipeline": pl_perm["pipeline"], "evidence": info["evidence_tokens"]})

    diffs: List[str] = []
    for ok in sorted(set(dec_orig.keys()) | set(dec_perm.keys())):
        if dec_orig.get(ok) != dec_perm.get(ok):
            diffs.append(f"{ok}:orig={dec_orig.get(ok)}!=perm={dec_perm.get(ok)}")

    return {
        "regions_checked": len(dec_orig),
        "diff_count": len(diffs),
        "diffs": diffs,
        "passed": len(diffs) == 0 and len(dec_orig) > 0,
    }


# ---------------------------------------------------------------------------
# 4. Full M2-03C Pipeline Orchestrator (C01–C05)
# ---------------------------------------------------------------------------


def _normalize_rel_posix(path_str: str) -> str:
    return Path(path_str).as_posix().lstrip("./")


def _is_sha256_hex(val: Any) -> bool:
    return isinstance(val, str) and len(val) == 64 and all(c in "0123456789abcdefABCDEF" for c in val)


def _verify_source_against_inventory(
    source_manifest_path: Path,
    source_manifest: Dict[str, Any],
    source_run_dir: Path,
    inventory_path: Path,
) -> Dict[str, Any]:
    """Verify source manifest SHA-256 and exact set of graph paths + SHA-256 against independent inventory.

    Allows intact copies of the source run at any directory path (`source_run_dir`), while rejecting
    any altered manifest, altered graph JSON, missing graph, or unexpected extra graph BEFORE extraction.
    Does NOT hardcode graph/part/region counts and NEVER trusts the input manifest as its own reference.
    """
    inv_path = Path(inventory_path).resolve()
    if not inv_path.is_file():
        raise FileNotFoundError(f"Missing independent source inventory: {inv_path}")
    inv_doc = _read_json(inv_path)
    if not isinstance(inv_doc, dict):
        raise ValueError(f"Invalid source inventory JSON object: {inv_path}")

    exp_manifest_sha = inv_doc.get("manifest_sha256")
    exp_graphs_raw = inv_doc.get("graphs")
    if not _is_sha256_hex(exp_manifest_sha):
        raise ValueError(f"Source inventory missing valid 'manifest_sha256': {inv_path}")
    if not isinstance(exp_graphs_raw, list) or not exp_graphs_raw:
        raise ValueError(f"Source inventory missing non-empty 'graphs' list: {inv_path}")

    exp_manifest_sha = exp_manifest_sha.lower()
    exp_graphs: Dict[str, str] = {}
    for idx_i, entry in enumerate(exp_graphs_raw):
        if not isinstance(entry, dict) or not entry.get("path") or not _is_sha256_hex(entry.get("sha256")):
            raise ValueError(f"Invalid graph entry #{idx_i} in source inventory: {inv_path}")
        rel_p = _normalize_rel_posix(str(entry["path"]))
        if rel_p in exp_graphs:
            raise ValueError(f"Duplicate graph path in source inventory: {rel_p}")
        exp_graphs[rel_p] = str(entry["sha256"]).lower()

    errors: List[str] = []

    actual_manifest_sha = sha256_file(source_manifest_path).lower()
    if actual_manifest_sha != exp_manifest_sha:
        errors.append(f"manifest_sha256_mismatch:expected={exp_manifest_sha}:got={actual_manifest_sha}")

    g1_map = source_manifest.get("g1_part_graphs")
    if not isinstance(g1_map, dict) or not g1_map:
        errors.append("source_manifest_missing_g1_part_graphs")
        actual_paths: set[str] = set()
    else:
        actual_paths = {
            _normalize_rel_posix(
                f"part_graphs/synthetic/{gk}/part_graph.json"
                if str(gk).startswith("synthetic_")
                else f"part_graphs/{gk}/part_graph.json"
            )
            for gk in g1_map.keys()
        }

    expected_paths = set(exp_graphs.keys())
    missing_paths = sorted(expected_paths - actual_paths)
    extra_paths = sorted(actual_paths - expected_paths)
    if missing_paths:
        errors.append(f"missing_inventory_graphs:{missing_paths}")
    if extra_paths:
        errors.append(f"unexpected_extra_graphs:{extra_paths}")

    verified_graphs: Dict[str, str] = {}
    for rel_p in sorted(expected_paths):
        pg_path = source_run_dir / Path(rel_p)
        if not pg_path.is_file():
            errors.append(f"missing_graph_file:{rel_p}")
            continue
        got_sha = sha256_file(pg_path).lower()
        exp_sha = exp_graphs[rel_p]
        if got_sha != exp_sha:
            errors.append(f"graph_sha256_mismatch:{rel_p}:expected={exp_sha}:got={got_sha}")
        else:
            verified_graphs[rel_p] = got_sha

    if errors:
        raise ValueError(f"Source inventory verification failed against {inv_path}: {'; '.join(errors)}")

    return {
        "verified": True,
        "inventory_path": str(inv_path),
        "inventory_sha256": sha256_file(inv_path),
        "manifest_sha256": actual_manifest_sha,
        "graphs_verified_count": len(verified_graphs),
        "graphs_verified_sha256": verified_graphs,
    }


def _snapshot_m2_03c_protected(
    root: Path,
    source_manifest_path: Path,
    graph_paths: Sequence[Path],
    benchmark_dir: Path,
    source_inventory_path: Optional[Path] = None,
) -> Dict[str, Optional[str]]:
    targets: List[Path] = [
        source_manifest_path,
        root / "scripts/accept_m203c.py",
        root / "scripts/accept_m203c_inputs.py",
        root / "scripts/accept_m203b_g5.py",
        root / "runs/auto/latest.json",
        root / "runs/m1/latest.json",
        root / "godot/studio/studio.tscn",
        root / "godot/studio/studio.gd",
        root / "godot/studio/asset_types.gd",
    ]
    if source_inventory_path is not None:
        targets.append(source_inventory_path)
    targets.extend(graph_paths)
    for name in ("front", "crossed", "cape", "armor", "spear"):
        targets.append(benchmark_dir / name / "analysis.json")
        targets.append(benchmark_dir / name / "original.png")
    return {str(p.resolve()): (sha256_file(p) if p.is_file() else None) for p in targets}


def _discover_verified_source_graphs(source_run_dir: Path, source_manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Discover & validate all `part_graph.json` files from the verified M2-03B source run (NO hardcoded counts!)."""
    g1_map = source_manifest.get("g1_part_graphs")
    if not isinstance(g1_map, dict) or not g1_map:
        raise ValueError("Source manifest missing 'g1_part_graphs'.")

    graphs_info: List[Dict[str, Any]] = []
    for gk in sorted(g1_map.keys()):
        g_rel_dir = f"part_graphs/synthetic/{gk}" if gk.startswith("synthetic_") else f"part_graphs/{gk}"
        g_dir = source_run_dir / g_rel_dir
        pg_path = g_dir / "part_graph.json"
        if not pg_path.is_file():
            raise FileNotFoundError(f"Missing part_graph.json for {gk}: {pg_path}")
        g_doc = _read_json(pg_path)
        val = validate_part_graph(g_dir, g_doc)
        if not val["valid"]:
            raise ValueError(f"Input part_graph failed contract/hash validation ({gk}): {val['errors']}")
        # Verify every part has >=1 region with unique region_id and valid existing mask!
        seen_rids: set[Tuple[str, str]] = set()
        for p in g_doc.get("parts") or []:
            regs = p.get("regions")
            if not isinstance(regs, list) or len(regs) == 0:
                raise ValueError(f"Part missing regions in {gk}: {p.get('id')}")
            for reg in regs:
                rk = (str(p["id"]), str(reg["id"]))
                if rk in seen_rids:
                    raise ValueError(f"Duplicate region key in {gk}: {rk}")
                seen_rids.add(rk)
                rm_id = reg.get("mask")
                if not rm_id or rm_id not in g_doc["resources"]:
                    raise ValueError(f"Missing region mask resource in {gk}: {rk} -> {rm_id}")
                rm_p = g_dir / g_doc["resources"][rm_id]["path"]
                if not rm_p.is_file():
                    raise FileNotFoundError(f"Missing region mask file in {gk}: {rm_p}")
        graphs_info.append({
            "graph_key": gk,
            "graph_dir": g_dir,
            "part_graph_path": pg_path,
            "part_graph_sha256": sha256_file(pg_path),
            "graph_doc": g_doc,
        })
    return graphs_info


def _evaluate_c04_benchmarks(blinded_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Evaluate C04 target motion benchmarks strictly on blinded outputs (reporting exact evidence source!)."""
    by_key = {(r["asset_id"], r["part_id"], r["region_id"]): r for r in blinded_rows}
    targets = [
        ("front_fix1", "part_left_boot", "reg_left_boot_cuff", "weighted", "Cổ ủng trái (front_fix1)"),
        ("front_fix1", "part_right_boot", "reg_right_boot_cuff", "weighted", "Cổ ủng phải (front_fix1)"),
        ("front_fix1", "part_left_boot", "reg_left_boot_sole", "rigid", "Đế ủng trái (front_fix1)"),
        ("front_fix1", "part_right_boot", "reg_right_boot_sole", "rigid", "Đế ủng phải (front_fix1)"),
        ("front_fix1", "part_hem_front", "reg_hem_front_main", "cloth", "Tà trước tự do (front_fix1)"),
        ("front_fix1", "part_rear_hem", "reg_rear_hem_main", "cloth", "Tà sau tự do (front_fix1)"),
        ("armor", "part_plate", "reg_plate_main", "rigid", "Giáp cứng (armor)"),
        ("spear", "part_weapon", "reg_weapon_main", "rigid", "Giáo cứng (spear)"),
        ("cape", "part_cloak", "reg_cloak_main", "cloth", "Áo choàng tự do (cape)"),
        ("synthetic_creature_tail", "part_tail", "reg_tail", "chain", "Đuôi sinh vật (mẫu tổng hợp Creature)"),
        ("synthetic_object_chest_boneless", "part_chest_lid", "reg_lid", "rigid", "Nắp rương bản lề (mẫu tổng hợp Object)"),
        ("synthetic_environment_tree_canopy", "part_ground", "reg_ground", "static", "Mặt đất tĩnh (mẫu tổng hợp Environment)"),
    ]
    out: List[Dict[str, Any]] = []
    for aid, pid, rid, exp_mot, label_vi in targets:
        row = by_key.get((aid, pid, rid))
        got_mot = row["proposal"]["motion"] if row else "missing"
        sources = sorted({it["source"] for it in (row["evidence_items"] if row else [])})
        tokens = list(row["evidence_tokens"]) if row else []
        out.append({
            "label_vi": label_vi,
            "asset_id": aid,
            "part_id": pid,
            "region_id": rid,
            "pipeline": row["pipeline"] if row else "unknown",
            "expected_motion": exp_mot,
            "inferred_motion_blinded": got_mot,
            "matched": got_mot == exp_mot,
            "evidence_tokens": tokens,
            "inference_sources": sources,
            "state": row["state"] if row else "missing",
        })
    return out


def generate_m2_03c_markdown_tables(manifest: Dict[str, Any]) -> str:
    """Auto-generate deterministic Vietnamese Markdown tables for M2_03C_RESULT.md directly from manifest data."""
    lines: List[str] = []

    # Table 1: Per-pipeline summary (C01 / C03)
    lines.append("### Bảng 1 (C01/C03). Thống kê đề xuất theo từng pipeline (chế độ ẩn nhãn `independent_blinded`)\n")
    lines.append("| Pipeline | Phạm vi dữ liệu | Số đồ thị | Tổng vùng | Vùng `auto` | Vùng `review` | Chuyển động có căn cứ | Chuyển động `unknown` | Vật liệu `unknown` | Khớp chuyển động tham chiếu (trên vùng có đề xuất) |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    ps = manifest["pipeline_summary"]
    scope_vi = {
        "character": "5 ảnh thật + `front_fix1` (có rig)",
        "creature": "Mẫu tổng hợp (chưa có ảnh thật)",
        "object": "Mẫu tổng hợp không xương (chưa có ảnh thật)",
        "environment": "Mẫu tổng hợp (chưa có ảnh thật)",
    }
    for pl in VALID_PIPELINES:
        d = ps[pl]
        acc_txt = f"`{d['motion_match_on_proposed']}/{d['motion_proposed']}`" if d["motion_proposed"] > 0 else "`0/0`"
        lines.append(
            f"| `{pl}` | {scope_vi[pl]} | {d['graphs']} | **{d['regions']}** | {d['auto']} | {d['review']} | "
            f"**{d['motion_proposed']}** | {d['motion_unknown']} | {d['material_unknown']} | {acc_txt} |"
        )
    tot = manifest["totals"]
    lines.append(
        f"| **Tổng cộng** | {tot['graphs']} đồ thị · {tot['parts']} bộ phận | **{tot['graphs']}** | **{tot['regions']}** | {tot['auto']} | {tot['review']} | "
        f"**{tot['motion_proposed']}** | {tot['motion_unknown']} | {tot['material_unknown']} | **`{tot['motion_match_on_proposed']}/{tot['motion_proposed']}`** |"
    )

    # Table 2: C04 Landmark Motion Verification (Blinded)
    lines.append("\n### Bảng 2 (C04). Đối chiếu chuyển động các vùng mốc ở chế độ ẩn nhãn (không đọc nhãn/ID/tên tệp)\n")
    lines.append("| Vùng mốc | Tài sản / Vùng | Pipeline | Kỳ vọng C04 | Suy luận ẩn nhãn | Dấu hiệu (`evidence`) | Nguồn suy luận | Trạng thái |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for c in manifest["c04_landmarks"]:
        toks = ", ".join(f"`{t}`" for t in c["evidence_tokens"]) or "—"
        srcs = ", ".join(f"`{s}`" for s in c["inference_sources"]) or "—"
        st = "**ĐẠT**" if c["matched"] else "**LỆCH**"
        lines.append(
            f"| {c['label_vi']} | `{c['asset_id']}` / `{c['region_id']}` | `{c['pipeline']}` | `{c['expected_motion']}` | "
            f"**`{c['inferred_motion_blinded']}`** | {toks} | {srcs} | {st} |"
        )

    # Table 3: Per-graph C01/C03 contract & ID/Order Invariance
    lines.append(f"\n### Bảng 3 (C01/C03). Xác minh {tot['graphs']} đồ thị đầu vào, bảo toàn nhãn đã duyệt & bất biến đổi ID/đảo thứ tự\n")
    lines.append("| Đồ thị (`asset_id`) | Pipeline | Bộ phận / Vùng | Bảo toàn nhãn duyệt | Sai lệch đổi ID + đảo thứ tự | Trạng thái |")
    lines.append("|---|---|---:|---|---:|---|")
    for g in manifest["graphs_audit"]:
        inv = g["id_order_invariance"]
        ok = inv["passed"] and g["approved_values_preserved"]
        lines.append(
            f"| `{g['asset_id']}` | `{g['pipeline']}` | {g['parts']} / {g['regions']} | "
            f"{'Nguyên vẹn (0 sửa)' if g['approved_values_preserved'] else 'LỖI'} | **`{inv['diff_count']}/{inv['regions_checked']}`** | "
            f"{'**ĐẠT**' if ok else '**LỖI**'} |"
        )

    return "\n".join(lines) + "\n"


def run_m2_03c_pipeline(
    out_dir: Path,
    *,
    source_manifest_path: Path = DEFAULT_FIX5_MANIFEST,
    source_inventory_path: Optional[Path] = DEFAULT_FIX5_INVENTORY,
    input_mode: str = "verified_inventory",
    benchmark_dir: Path = DEFAULT_BENCHMARK_DIR,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run full M2-03C v1 pipeline (C01–C05) into an isolated `runs/m2-03c/<id>/` directory.

    `input_mode`:
    - `"verified_inventory"` (default): strictly verifies manifest SHA-256 and exact graph path/SHA-256
      set against `source_inventory_path` (default `runs/review-m203b-fix5-481a/inputs.json`) BEFORE
      any extraction, allows intact copies at another directory, NEVER silently downgrades gates, and
      outputs `status = "completed_verified"` only when all C01–C05 gates pass.
    - `"custom_unverified"`: explicit opt-in mode for custom synthetic/signalless test runs; still enforces
      full `validate_part_graph`, resource SHA-256, unique region keys, protected integrity, and C03
      invariance, and outputs `status = "completed_custom_unverified"` (never `"completed_verified"`).
    """
    if input_mode not in VALID_INPUT_MODES:
        raise ValueError(f"Unsupported input_mode: {input_mode!r} (expected one of {VALID_INPUT_MODES})")

    out_dir = Path(out_dir).resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty M2-03C output directory: {out_dir}")

    source_manifest_path = Path(source_manifest_path).resolve()
    if not source_manifest_path.is_file():
        raise FileNotFoundError(f"Missing M2-03B source manifest: {source_manifest_path}")
    source_manifest = _read_json(source_manifest_path)
    if source_manifest.get("status") != "completed_godot_verified":
        raise ValueError(f"Source M2-03B manifest is not verified: {source_manifest.get('status')}")

    source_run_dir = source_manifest_path.parent
    cfg = copy.deepcopy(config if config is not None else DEFAULT_M2_03C_CONFIG)

    t0 = time.perf_counter()
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    logs: List[str] = [f"[{now_iso}] Starting M2-03C ({M2_03C_VERSION}, input_mode={input_mode}) from {source_manifest_path}"]

    # 1a. In verified_inventory mode, verify manifest & all graph paths/SHA-256 against independent inventory FIRST!
    inventory_verification: Optional[Dict[str, Any]] = None
    inv_path_resolved: Optional[Path] = None
    if input_mode == "verified_inventory":
        if source_inventory_path is None:
            raise ValueError("verified_inventory mode requires a non-None source_inventory_path.")
        inv_path_resolved = Path(source_inventory_path).resolve()
        inventory_verification = _verify_source_against_inventory(
            source_manifest_path,
            source_manifest,
            source_run_dir,
            inv_path_resolved,
        )
        logs.append(
            f"Verified source inventory ({inv_path_resolved}): "
            f"manifest={inventory_verification['manifest_sha256'][:16]} "
            f"graphs={inventory_verification['graphs_verified_count']} OK"
        )
    else:
        logs.append("Custom unverified input mode explicitly requested (skipping fix5 inventory lock; full schema/resource/invariance checks still active).")

    # 1b. Validate ALL source graphs, internal resource hashes, masks & region keys BEFORE extraction!
    graphs_info = _discover_verified_source_graphs(source_run_dir, source_manifest)
    graph_paths = [g["part_graph_path"] for g in graphs_info]
    before_hashes = _snapshot_m2_03c_protected(
        ROOT,
        source_manifest_path,
        graph_paths,
        Path(benchmark_dir),
        source_inventory_path=inv_path_resolved,
    )

    # Load anonymized rig context ONLY for `front_fix1` (where `bundle/` exists!)
    rig_bundle_dir = source_run_dir / "bundle"
    front_rig_ctx = _load_anonymized_rig_context(rig_bundle_dir if rig_bundle_dir.is_dir() else None)

    out_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = out_dir / "config_locked.json"
    _atomic_write_json(cfg_path, cfg)
    cfg_sha = sha256_file(cfg_path)
    logs.append(f"Locked config SHA-256: {cfg_sha[:16]} | Verified {len(graphs_info)} source part_graph.json files.")

    # 2. Run Mode 1 (`preserve_approved`) & Mode 2 (`independent_blinded`) + ID/order invariance!
    profiles_preserve: List[Dict[str, Any]] = []
    profiles_blinded: List[Dict[str, Any]] = []
    graphs_audit: List[Dict[str, Any]] = []
    seen_global_keys: set[Tuple[str, str, str]] = set()

    for ginfo in graphs_info:
        gk = ginfo["graph_key"]
        gdir = ginfo["graph_dir"]
        gdoc = ginfo["graph_doc"]
        gsha = ginfo["part_graph_sha256"]
        asset_id = str(gdoc["asset"]["id"])
        pipeline = str(gdoc["asset"]["pipeline"])
        rig_ctx = front_rig_ctx if _graph_matches_rig_context(gdir, gdoc, front_rig_ctx) else None

        # Blinded extraction (completely isolated from original labels/IDs/filenames!)
        blinded_pl, anon_to_orig = build_blinded_graph_payload(gdir, gdoc, rig_ctx=rig_ctx)
        ev_by_anon = extract_region_evidence_blinded(blinded_pl, config=cfg)
        ev_by_orig: Dict[Tuple[str, str], Dict[str, Any]] = {
            anon_to_orig[ak]: v for ak, v in ev_by_anon.items()
        }

        # Verify ID-rename + list-reverse + label-poisoning invariance (C03!)
        inv_res = verify_blinded_id_and_order_invariance(gdir, gdoc, rig_ctx=rig_ctx, config=cfg)
        if not inv_res["passed"]:
            raise RuntimeError(f"C03 ID/order invariance failed on {asset_id}: {inv_res['diffs']}")

        # Assemble exact 1 row per (asset_id, part_id, region_id) for BOTH modes!
        gdoc_before_sha = sha256_file(ginfo["part_graph_path"])
        region_count = 0
        for p in gdoc["parts"]:
            pid = str(p["id"])
            for reg in p["regions"]:
                rid = str(reg["id"])
                gkey = (asset_id, pid, rid)
                if gkey in seen_global_keys:
                    raise ValueError(f"Duplicate global region key: {gkey}")
                seen_global_keys.add(gkey)
                region_count += 1

                ev_info = ev_by_orig[(pid, rid)]
                cls_res = classify_region({"pipeline": pipeline, "evidence": ev_info["evidence_tokens"]})
                approved_mat = str(reg["material"])
                approved_mot = str(reg["motion"])

                # Blinded record (NO approved labels used in decision; reference motion recorded ONLY for offline audit!)
                blinded_row = {
                    "asset_id": asset_id,
                    "part_id": pid,
                    "region_id": rid,
                    "pipeline": pipeline,
                    "mode": "independent_blinded",
                    "source_hash": gsha,
                    "evidence_tokens": ev_info["evidence_tokens"],
                    "evidence_items": ev_info["evidence_items"],
                    "metrics": ev_info["metrics"],
                    "proposal": {
                        "material": cls_res["material"],
                        "motion": cls_res["motion"],
                        "elasticity": None,
                    },
                    "used": cls_res["used"],
                    "reason": cls_res["reason"],
                    "state": cls_res["state"],
                    "confidence": None,
                    "protected_manual_values": None,
                    "audit_reference_motion": approved_mot,
                }
                profiles_blinded.append(blinded_row)

                # Preserve-approved record (protects existing manually approved values, never overwrites!)
                preserve_row = {
                    "asset_id": asset_id,
                    "part_id": pid,
                    "region_id": rid,
                    "pipeline": pipeline,
                    "mode": "preserve_approved",
                    "source_hash": gsha,
                    "evidence_tokens": ev_info["evidence_tokens"],
                    "evidence_items": ev_info["evidence_items"],
                    "metrics": ev_info["metrics"],
                    "proposal": {
                        "material": cls_res["material"],
                        "motion": cls_res["motion"],
                        "elasticity": None,
                    },
                    "used": cls_res["used"],
                    "reason": cls_res["reason"],
                    "state": cls_res["state"],
                    "confidence": None,
                    "protected_manual_values": {
                        "material": approved_mat,
                        "motion": approved_mot,
                        "preserved_unmodified": True,
                    },
                }
                profiles_preserve.append(preserve_row)

        gdoc_after_sha = sha256_file(ginfo["part_graph_path"])
        graphs_audit.append({
            "graph_key": gk,
            "asset_id": asset_id,
            "pipeline": pipeline,
            "part_graph_sha256": gsha,
            "parts": len(gdoc["parts"]),
            "regions": region_count,
            "approved_values_preserved": (gdoc_before_sha == gdoc_after_sha),
            "id_order_invariance": inv_res,
        })
        logs.append(f"  [{pipeline}] {asset_id}: {len(gdoc['parts'])} parts, {region_count} regions, invariance_diff={inv_res['diff_count']}")

    # Sort deterministically by (asset_id, part_id, region_id)
    profiles_preserve.sort(key=lambda r: (r["asset_id"], r["part_id"], r["region_id"]))
    profiles_blinded.sort(key=lambda r: (r["asset_id"], r["part_id"], r["region_id"]))

    # 3. Compute per-pipeline statistics & C03/C04 checks
    pipeline_summary: Dict[str, Dict[str, int]] = {
        pl: {
            "graphs": 0,
            "parts": 0,
            "regions": 0,
            "auto": 0,
            "review": 0,
            "motion_proposed": 0,
            "motion_unknown": 0,
            "material_unknown": 0,
            "motion_match_on_proposed": 0,
            "motion_mismatch_on_proposed": 0,
        }
        for pl in VALID_PIPELINES
    }
    for ga in graphs_audit:
        ps = pipeline_summary[ga["pipeline"]]
        ps["graphs"] += 1
        ps["parts"] += ga["parts"]

    wrong_cases: List[Dict[str, Any]] = []
    review_cases: List[Dict[str, Any]] = []
    for row in profiles_blinded:
        ps = pipeline_summary[row["pipeline"]]
        ps["regions"] += 1
        if row["state"] == "auto":
            ps["auto"] += 1
        else:
            ps["review"] += 1
            review_cases.append({
                "asset_id": row["asset_id"],
                "part_id": row["part_id"],
                "region_id": row["region_id"],
                "pipeline": row["pipeline"],
                "material": row["proposal"]["material"],
                "motion": row["proposal"]["motion"],
                "reason": row["reason"],
            })
        if row["proposal"]["material"] == "unknown":
            ps["material_unknown"] += 1
        if row["proposal"]["motion"] != "unknown":
            ps["motion_proposed"] += 1
            if row["proposal"]["motion"] == row["audit_reference_motion"]:
                ps["motion_match_on_proposed"] += 1
            else:
                ps["motion_mismatch_on_proposed"] += 1
                wrong_cases.append({
                    "asset_id": row["asset_id"],
                    "part_id": row["part_id"],
                    "region_id": row["region_id"],
                    "pipeline": row["pipeline"],
                    "proposed_motion": row["proposal"]["motion"],
                    "reference_motion": row["audit_reference_motion"],
                    "evidence_tokens": row["evidence_tokens"],
                    "reason": row["reason"],
                })
        else:
            ps["motion_unknown"] += 1

    totals = {
        k: sum(pipeline_summary[pl][k] for pl in VALID_PIPELINES)
        for k in ("graphs", "parts", "regions", "auto", "review", "motion_proposed", "motion_unknown", "material_unknown", "motion_match_on_proposed", "motion_mismatch_on_proposed")
    }

    # Verify C03 non-triviality: EVERY pipeline MUST have >= 1 grounded non-unknown motion proposal!
    c03_every_pipeline_has_motion = all(pipeline_summary[pl]["motion_proposed"] >= 1 for pl in VALID_PIPELINES)
    c04_landmarks = _evaluate_c04_benchmarks(profiles_blinded)
    c04_all_matched = all(c["matched"] for c in c04_landmarks)

    after_hashes = _snapshot_m2_03c_protected(
        ROOT,
        source_manifest_path,
        graph_paths,
        Path(benchmark_dir),
        source_inventory_path=inv_path_resolved,
    )
    protected_ok = (before_hashes == after_hashes)

    # Write `profiles.json` (preserve_approved) and `profiles_blinded.json` (independent_blinded)
    profiles_path = out_dir / "profiles.json"
    blinded_path = out_dir / "profiles_blinded.json"
    _atomic_write_json(profiles_path, {
        "version": M2_03C_VERSION,
        "mode": "preserve_approved",
        "config_sha256": cfg_sha,
        "source_manifest_sha256": sha256_file(source_manifest_path),
        "region_count": len(profiles_preserve),
        "profiles": profiles_preserve,
    })
    _atomic_write_json(blinded_path, {
        "version": M2_03C_VERSION,
        "mode": "independent_blinded",
        "config_sha256": cfg_sha,
        "source_manifest_sha256": sha256_file(source_manifest_path),
        "region_count": len(profiles_blinded),
        "profiles": profiles_blinded,
    })

    elapsed_sec = round(time.perf_counter() - t0, 3)
    strict_benchmark = (input_mode == "verified_inventory")
    gate_errors: List[str] = []
    if not protected_ok:
        gate_errors.append("protected_files_modified")
    if strict_benchmark and not c03_every_pipeline_has_motion:
        gate_errors.append("c03_pipeline_missing_grounded_motion")
    if strict_benchmark and not c04_all_matched:
        gate_errors.append(f"c04_landmarks_failed:{[c['region_id'] for c in c04_landmarks if not c['matched']]}")
    if any(not g["id_order_invariance"]["passed"] for g in graphs_audit):
        gate_errors.append("c03_invariance_failed")

    if gate_errors:
        final_status = "failed_validation"
    elif input_mode == "verified_inventory":
        final_status = "completed_verified"
    else:
        final_status = "completed_custom_unverified"

    manifest: Dict[str, Any] = {
        "version": M2_03C_VERSION,
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "input_mode": input_mode,
        "status": final_status,
        "gate_errors": gate_errors,
        "created_at_utc": now_iso,
        "elapsed_sec": elapsed_sec,
        "out_dir": str(out_dir),
        "config_sha256": cfg_sha,
        "inputs": {
            "source_manifest_path": str(source_manifest_path),
            "source_manifest_sha256": sha256_file(source_manifest_path),
            "source_inventory_path": str(inv_path_resolved) if inv_path_resolved else None,
            "source_inventory_sha256": inventory_verification["inventory_sha256"] if inventory_verification else None,
            "benchmark_dir": str(benchmark_dir),
        },
        "inventory_verification": inventory_verification,
        "artifacts": {
            "profiles_json": "profiles.json",
            "profiles_json_sha256": sha256_file(profiles_path),
            "profiles_blinded_json": "profiles_blinded.json",
            "profiles_blinded_json_sha256": sha256_file(blinded_path),
            "config_locked_json": "config_locked.json",
        },
        "graphs_audit": graphs_audit,
        "pipeline_summary": pipeline_summary,
        "totals": totals,
        "c03_every_pipeline_has_motion": c03_every_pipeline_has_motion,
        "c03_all_invariance_passed": all(g["id_order_invariance"]["passed"] for g in graphs_audit),
        "c04_landmarks": c04_landmarks,
        "c04_all_matched": c04_all_matched,
        "wrong_motion_cases": wrong_cases,
        "review_cases_count": len(review_cases),
        "protected_integrity": {
            "before_count": len(before_hashes),
            "after_count": len(after_hashes),
            "all_protected_files_unchanged": protected_ok,
            "before_hashes": before_hashes,
        },
    }

    tables_md = generate_m2_03c_markdown_tables(manifest)
    (out_dir / "m2_03c_tables.md").write_text(tables_md, encoding="utf-8")
    logs.append(f"Completed in {elapsed_sec}s | status={manifest['status']} | protected={len(before_hashes)} unchanged={protected_ok}")
    (out_dir / "m2_03c.log").write_text("\n".join(logs) + "\n", encoding="utf-8")
    _atomic_write_json(out_dir / "m2_03c_manifest.json", manifest)

    if gate_errors:
        raise RuntimeError(f"M2-03C acceptance gate failed: {gate_errors}")
    return manifest
