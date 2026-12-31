class_name StudioRotationGapAnalyzer
extends RefCounted

# Phan tich vung co the thieu khi xoay cung 1 lop (M1.5-05) — chay 100% ngoai tuyen tren CPU:
# - Chay duoc voi mot anh (khong yeu cau bo bon goc nhin).
# - So sanh anh ghep goc o 0° voi anh ghep sau xoay cung trang thai hien thi lop trong he toa do anh nguon.
# - Phan biet ro:
#   1. possible_missing_joint_gap : Vung co kha nang thieu o cho noi / khop xoay (do cam #ff4060)
#   2. needs_review               : Vung chua du bang chung / thieu ngu canh / tach lop ke xa tam (vang #ffc76b)
#   3. newly_exposed_background   : Vung vua lo nen tu nhien khi chi/ta di chuyen (xanh lam #4cc9f0)
#   4. out_of_bounds_edge         : Vung vuot bien khung anh nguon (tim #d966ff)
#   + Tach rieng thong ke: occluded_by_other_layer_px (lop khac da che kin) va preexisting_transparent_px (nen von trong suot).
# - Khong tu to, khong sua mask goc, khong thay doi lich su diem xoay.

const SCHEMA_VERSION := "studio-rotation-gap-analysis.v1"
const DEFAULT_EXPORT_REL := "runs/studio-gap-exports"
const ALPHA_THRESHOLD := 1 # alpha > 0 la co noi dung, alpha == 0 la nen trong suot

const CODE_NONE := 0
const CODE_JOINT_GAP := 1
const CODE_NEEDS_REVIEW := 2
const CODE_EXPOSED_BG := 3
const CODE_OOB_EDGE := 4

const CATEGORY_INFO := {
    1: {
        "id": "possible_missing_joint_gap",
        "label_vi": "Nghi thiếu ở chỗ nối",
        "hex": "#ff4060",
        "export_rgba": [255, 64, 96, 255],
        "overlay_fill": [255, 64, 96, 155],
        "overlay_edge": [255, 110, 138, 245],
    },
    2: {
        "id": "needs_review",
        "label_vi": "Cần xem xét",
        "hex": "#ffc76b",
        "export_rgba": [255, 199, 107, 255],
        "overlay_fill": [255, 199, 107, 145],
        "overlay_edge": [255, 222, 150, 245],
    },
    3: {
        "id": "newly_exposed_background",
        "label_vi": "Vùng vừa lộ nền",
        "hex": "#4cc9f0",
        "export_rgba": [76, 201, 240, 255],
        "overlay_fill": [76, 201, 240, 115],
        "overlay_edge": [125, 226, 255, 225],
    },
    4: {
        "id": "out_of_bounds_edge",
        "label_vi": "Vùng vượt biên ảnh",
        "hex": "#d966ff",
        "export_rgba": [217, 102, 255, 255],
        "overlay_fill": [217, 102, 255, 185],
        "overlay_edge": [238, 165, 255, 255],
    },
}

static func _get_or_build_stack_cache(stack: Dictionary) -> Dictionary:
    if stack.has("_gap_cache"):
        return stack["_gap_cache"]
    var dims: Vector2i = stack.dims
    var w: int = dims.x
    var h: int = dims.y
    var below_im: Image = stack.below
    var above_im: Image = stack.above
    var active_im: Image = stack.active_img
    var active_vis: bool = bool(stack.active_visible) and active_im != null

    var below_bytes: PackedByteArray = below_im.get_data()
    var above_bytes: PackedByteArray = above_im.get_data()
    var active_bytes: PackedByteArray = active_im.get_data() if active_im != null else PackedByteArray()

    var total_px: int = w * h
    var other_mask := PackedByteArray()
    other_mask.resize(total_px)
    var a0_mask := PackedByteArray()
    a0_mask.resize(total_px)

    var min_x: int = w
    var min_y: int = h
    var max_x: int = -1
    var max_y: int = -1
    var c0_opaque_px: int = 0

    for i in range(total_px):
        var o4: int = i * 4 + 3
        var has_o: bool = (below_bytes[o4] >= ALPHA_THRESHOLD) or (above_bytes[o4] >= ALPHA_THRESHOLD)
        var has_a0: bool = active_vis and (active_bytes[o4] >= ALPHA_THRESHOLD)
        if has_o:
            other_mask[i] = 1
        if has_a0:
            a0_mask[i] = 1
            var x: int = i % w
            var y: int = i / w
            if x < min_x: min_x = x
            if x > max_x: max_x = x
            if y < min_y: min_y = y
            if y > max_y: max_y = y
        if has_o or has_a0:
            c0_opaque_px += 1

    var src_bbox := Rect2i() if max_x < min_x else Rect2i(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)

    # Identify true visible rest attachment seam pixels: pixels of A0 8-adjacent to visible O outside A0 (O && !A0)
    # This avoids treating hidden under-overlap recovery pads tucked strictly behind A0 as new external seams!
    var seam_grid := PackedByteArray()
    seam_grid.resize(total_px)
    var seam_pts: Array[Vector2i] = []
    if src_bbox.size.x > 0 and src_bbox.size.y > 0:
        for y in range(src_bbox.position.y, src_bbox.end.y):
            var row_off: int = y * w
            for x in range(src_bbox.position.x, src_bbox.end.x):
                var idx: int = row_off + x
                if a0_mask[idx] == 0:
                    continue
                var touches_o: bool = false
                for dy in range(-1, 2):
                    var ny: int = y + dy
                    if ny < 0 or ny >= h:
                        continue
                    var nrow: int = ny * w
                    for dx in range(-1, 2):
                        if dx == 0 and dy == 0:
                            continue
                        var nx: int = x + dx
                        if nx >= 0 and nx < w:
                            var nidx: int = nrow + nx
                            if other_mask[nidx] == 1 and a0_mask[nidx] == 0:
                                touches_o = true
                                break
                    if touches_o:
                        break
                if touches_o:
                    seam_grid[idx] = 1
                    seam_pts.append(Vector2i(x, y))

    # Group seam pixels into 8-connected components so primary joint seam vs distal neighbor seam stay separate
    var seam_components: Array[Array] = []
    var vis_seam := PackedByteArray()
    vis_seam.resize(total_px)
    for pt: Vector2i in seam_pts:
        var sidx: int = pt.y * w + pt.x
        if vis_seam[sidx] == 1:
            continue
        var comp: Array[Vector2i] = []
        var q: Array[Vector2i] = [pt]
        vis_seam[sidx] = 1
        var head: int = 0
        while head < q.size():
            var cur: Vector2i = q[head]
            head += 1
            comp.append(cur)
            for dy in range(-2, 3):
                var ny: int = cur.y + dy
                if ny < 0 or ny >= h:
                    continue
                var nrow: int = ny * w
                for dx in range(-2, 3):
                    var nx: int = cur.x + dx
                    if nx < 0 or nx >= w:
                        continue
                    var nidx: int = nrow + nx
                    if seam_grid[nidx] == 1 and vis_seam[nidx] == 0:
                        vis_seam[nidx] = 1
                        q.append(Vector2i(nx, ny))
        seam_components.append(comp)

    var cache := {
        "dims": dims,
        "w": w,
        "h": h,
        "total_px": total_px,
        "other_mask": other_mask,
        "a0_mask": a0_mask,
        "src_bbox": src_bbox,
        "c0_opaque_px": c0_opaque_px,
        "seam_components": seam_components,
    }
    stack["_gap_cache"] = cache
    return cache

static func _rotate_pt(x: float, y: float, px: float, py: float, c: float, s: float) -> Vector2:
    var dx := x - px
    var dy := y - py
    return Vector2(px + dx * c - dy * s, py + dx * s + dy * c)

static func analyze(
    stack: Dictionary,
    render_res: Dictionary,
    pivot: Vector2i,
    angle_deg: float,
    context_info: Dictionary = {},
    pivot_source_label: String = "edited"
) -> Dictionary:
    var t0 := Time.get_ticks_usec()
    var cache := _get_or_build_stack_cache(stack)
    var dims: Vector2i = cache.dims
    var w: int = int(cache.w)
    var h: int = int(cache.h)
    var total_px: int = int(cache.total_px)
    var c0_opaque_px: int = int(cache.c0_opaque_px)

    var solo_id := String(context_info.get("solo_layer_id", ""))
    var hidden_layers: Array = context_info.get("hidden_layers", [])
    var total_layers: int = int(context_info.get("total_layers", 0))
    var visible_layers: int = int(context_info.get("visible_layers", total_layers))
    var context_limited: bool = (not solo_id.is_empty()) or (not hidden_layers.is_empty())
    var context_warning_vi := ""
    if not solo_id.is_empty():
        context_warning_vi = "Đang xem riêng lớp '%s' (không có lớp kề để đối chiếu chỗ nối): vùng lộ nền gần tâm xoay chỉ đánh dấu 'Cần xem xét'." % solo_id
    elif not hidden_layers.is_empty():
        context_warning_vi = "Đang ẩn %d/%d lớp (thiếu ngữ cảnh lớp kề): vùng gần chỗ nối chỉ đánh dấu 'Cần xem xét' thay vì kết luận chắc chắn." % [hidden_layers.size(), total_layers]

    var zero_counts := {
        "possible_missing_joint_gap_px": 0,
        "needs_review_px": 0,
        "newly_exposed_background_px": 0,
        "out_of_bounds_edge_px": 0,
        "oob_clipped_opaque_px": 0,
        "clipped_boundary_points": 0,
        "occluded_by_other_layer_px": 0,
        "preexisting_transparent_px": total_px - c0_opaque_px,
        "total_newly_exposed_px": 0,
    }

    var active_vis: bool = bool(stack.active_visible) and stack.active_img != null
    if absf(angle_deg) < 0.0001 or not active_vis:
        var empty_ov := Image.create_empty(w, h, false, Image.FORMAT_RGBA8)
        return {
            "ok": true,
            "schema_version": SCHEMA_VERSION,
            "sample_id": String(stack.sample_id),
            "layer_id": String(stack.layer_id),
            "dims": dims,
            "pivot": pivot,
            "pivot_source": pivot_source_label,
            "angle_deg": snappedf(angle_deg, 0.1),
            "alpha_threshold": ALPHA_THRESHOLD,
            "context_limited": context_limited,
            "context_warning_vi": context_warning_vi,
            "visibility_state": {
                "solo_layer_id": solo_id,
                "hidden_layers": hidden_layers.duplicate(),
                "visible_layers": visible_layers,
                "total_layers": total_layers,
            },
            "counts": zero_counts,
            "regions": [] as Array[Dictionary],
            "overlay_image": empty_ov,
            "u_rect": Rect2i(),
            "label_sub": PackedByteArray(),
            "elapsed_ms": snappedf(float(Time.get_ticks_usec() - t0) / 1000.0, 0.01),
        }

    var other_mask: PackedByteArray = cache.other_mask
    var a0_mask: PackedByteArray = cache.a0_mask
    var src_bbox: Rect2i = cache.src_bbox
    var seam_components: Array = cache.seam_components
    var rot_img: Image = render_res.get("rotated_layer", null)
    var rot_bytes: PackedByteArray = rot_img.get_data() if rot_img != null else PackedByteArray()

    # 1. Separate primary joint seam (closest to pivot) from distal neighbor seam(s)
    var primary_seam_pts: Array[Vector2i] = []
    var distal_seam_pts: Array[Vector2i] = []
    if not seam_components.is_empty():
        var comp_min_dists: Array[float] = []
        var global_min_d := 1e9
        var p_vec := Vector2(float(pivot.x), float(pivot.y))
        for comp_v: Variant in seam_components:
            var comp: Array = comp_v
            var md := 1e9
            for q: Vector2i in comp:
                var d := Vector2(float(q.x), float(q.y)).distance_to(p_vec)
                if d < md:
                    md = d
            comp_min_dists.append(md)
            if md < global_min_d:
                global_min_d = md
        var primary_thresh := maxf(48.0, global_min_d + 28.0)
        for ci in range(seam_components.size()):
            var comp: Array = seam_components[ci]
            if comp_min_dists[ci] <= primary_thresh:
                for q: Vector2i in comp:
                    primary_seam_pts.append(q)
            else:
                for q: Vector2i in comp:
                    distal_seam_pts.append(q)

    # 2. Compute tight union bbox U covering src_bbox & rotated layer bounds
    var rad := deg_to_rad(angle_deg)
    var cos_a := cos(rad)
    var sin_a := sin(rad)
    var px_f := float(pivot.x)
    var py_f := float(pivot.y)

    var ux0: int = src_bbox.position.x
    var uy0: int = src_bbox.position.y
    var ux1: int = src_bbox.end.x - 1
    var uy1: int = src_bbox.end.y - 1
    var corners: Array[Vector2] = [
        _rotate_pt(float(src_bbox.position.x), float(src_bbox.position.y), px_f, py_f, cos_a, sin_a),
        _rotate_pt(float(src_bbox.end.x - 1), float(src_bbox.position.y), px_f, py_f, cos_a, sin_a),
        _rotate_pt(float(src_bbox.position.x), float(src_bbox.end.y - 1), px_f, py_f, cos_a, sin_a),
        _rotate_pt(float(src_bbox.end.x - 1), float(src_bbox.end.y - 1), px_f, py_f, cos_a, sin_a),
    ]
    for cp: Vector2 in corners:
        ux0 = mini(ux0, int(floor(cp.x)))
        uy0 = mini(uy0, int(floor(cp.y)))
        ux1 = maxi(ux1, int(ceil(cp.x)))
        uy1 = maxi(uy1, int(ceil(cp.y)))
    ux0 = clampi(ux0 - 3, 0, w - 1)
    uy0 = clampi(uy0 - 3, 0, h - 1)
    ux1 = clampi(ux1 + 3, 0, w - 1)
    uy1 = clampi(uy1 + 3, 0, h - 1)

    var uw: int = ux1 - ux0 + 1
    var uh: int = uy1 - uy0 + 1
    var u_rect := Rect2i(ux0, uy0, uw, uh)
    var u_size: int = uw * uh

    var corridor := PackedByteArray()
    corridor.resize(u_size)
    var distal_collar := PackedByteArray()
    distal_collar.resize(u_size)
    var label_sub := PackedByteArray()
    label_sub.resize(u_size)

    # 3. Sweep primary joint seam pixels along exact rotation arc [0..angle_deg]
    var abs_rad := absf(rad)
    for q: Vector2i in primary_seam_pts:
        var qx := float(q.x)
        var qy := float(q.y)
        var r_dist := Vector2(qx - px_f, qy - py_f).length()
        var arc_px := r_dist * abs_rad
        var steps: int = clampi(int(ceil(arc_px * 2.0)) + 2, 4, 64)
        for st in range(steps + 1):
            var frac := float(st) / float(steps)
            var a_t := rad * frac
            var pt_t := _rotate_pt(qx, qy, px_f, py_f, cos(a_t), sin(a_t))
            var ix: int = int(round(pt_t.x))
            var iy: int = int(round(pt_t.y))
            if ix >= ux0 and ix <= ux1 and iy >= uy0 and iy <= uy1:
                corridor[(iy - uy0) * uw + (ix - ux0)] = 1
                # Also fill immediate 4-neighbors for small gaps along diagonal discretization if within arc
                var fx: int = int(floor(pt_t.x))
                var fy: int = int(floor(pt_t.y))
                if fx >= ux0 and fx <= ux1 and fy >= uy0 and fy <= uy1:
                    corridor[(fy - uy0) * uw + (fx - ux0)] = 1

    # 4. Sweep short capped collar for distal seam components (needs_review when single-layer detaches from static child limb)
    for q: Vector2i in distal_seam_pts:
        var qx := float(q.x)
        var qy := float(q.y)
        var r_dist := Vector2(qx - px_f, qy - py_f).length()
        var arc_px := r_dist * abs_rad
        if arc_px < 0.5:
            continue
        var max_frac := minf(1.0, 12.0 / maxf(1.0, arc_px))
        var steps: int = clampi(int(ceil(minf(arc_px, 12.0) * 1.5)) + 2, 3, 24)
        for st in range(steps + 1):
            var frac := (float(st) / float(steps)) * max_frac
            var a_t := rad * frac
            var pt_t := _rotate_pt(qx, qy, px_f, py_f, cos(a_t), sin(a_t))
            var ix: int = int(round(pt_t.x))
            var iy: int = int(round(pt_t.y))
            if ix >= ux0 and ix <= ux1 and iy >= uy0 and iy <= uy1:
                distal_collar[(iy - uy0) * uw + (ix - ux0)] = 1

    # 5. Classify every pixel inside union box U
    var gap_px: int = 0
    var review_px: int = 0
    var bg_px: int = 0
    var oob_edge_px: int = 0
    var occluded_px: int = 0
    var newly_covered_bg_px: int = 0
    var is_oob: bool = bool(render_res.get("out_of_bounds", false))

    for yy in range(uh):
        var gy: int = uy0 + yy
        var g_row: int = gy * w
        var u_row: int = yy * uw
        var on_y_edge: bool = (gy == 0 or gy == h - 1)
        for xx in range(uw):
            var gx: int = ux0 + xx
            var gidx: int = g_row + gx
            var uidx: int = u_row + xx
            var has_o: bool = (other_mask[gidx] == 1)
            var has_a0: bool = (a0_mask[gidx] == 1)
            var has_a1: bool = (not rot_bytes.is_empty()) and (rot_bytes[gidx * 4 + 3] >= ALPHA_THRESHOLD)

            if (not has_o) and (not has_a0) and has_a1:
                newly_covered_bg_px += 1

            if has_a0 and (not has_a1):
                if has_o:
                    occluded_px += 1
                else:
                    if corridor[uidx] == 1:
                        if context_limited:
                            label_sub[uidx] = CODE_NEEDS_REVIEW
                            review_px += 1
                        else:
                            label_sub[uidx] = CODE_JOINT_GAP
                            gap_px += 1
                    elif distal_collar[uidx] == 1:
                        label_sub[uidx] = CODE_NEEDS_REVIEW
                        review_px += 1
                    elif context_limited and Vector2(float(gx) - px_f, float(gy) - py_f).length() <= 32.0:
                        label_sub[uidx] = CODE_NEEDS_REVIEW
                        review_px += 1
                    else:
                        label_sub[uidx] = CODE_EXPOSED_BG
                        bg_px += 1
            elif is_oob and has_a1 and (on_y_edge or gx == 0 or gx == w - 1):
                # Mark visible rim pixels where rotated layer is clipped by canvas border
                label_sub[uidx] = CODE_OOB_EDGE
                oob_edge_px += 1

    # 6. Exact count of clipped opaque pixels exiting canvas bounds (only when out_of_bounds == true)
    var oob_clipped_opaque_px: int = 0
    if is_oob and src_bbox.size.x > 0:
        for y in range(src_bbox.position.y, src_bbox.end.y):
            var r_off: int = y * w
            var dy_f := float(y) - py_f
            for x in range(src_bbox.position.x, src_bbox.end.x):
                if a0_mask[r_off + x] == 0:
                    continue
                var dx_f := float(x) - px_f
                var rx: int = int(round(px_f + dx_f * cos_a - dy_f * sin_a))
                var ry: int = int(round(py_f + dx_f * sin_a + dy_f * cos_a))
                if rx < 0 or rx >= w or ry < 0 or ry >= h:
                    oob_clipped_opaque_px += 1

    # 7. Extract 4-connected components (regions) for all labeled pixels
    var visited := PackedByteArray()
    visited.resize(u_size)
    var regions: Array[Dictionary] = []
    var seq_by_code := {1: 0, 2: 0, 3: 0, 4: 0}

    for yy in range(uh):
        var u_row: int = yy * uw
        for xx in range(uw):
            var start_u: int = u_row + xx
            var code: int = label_sub[start_u]
            if code == CODE_NONE or visited[start_u] == 1:
                continue
            visited[start_u] = 1
            var queue_x: PackedInt32Array = PackedInt32Array([xx])
            var queue_y: PackedInt32Array = PackedInt32Array([yy])
            var q_head: int = 0
            var r_min_x: int = ux0 + xx
            var r_max_x: int = r_min_x
            var r_min_y: int = uy0 + yy
            var r_max_y: int = r_min_y
            var sum_x: float = 0.0
            var sum_y: float = 0.0
            var area: int = 0

            while q_head < queue_x.size():
                var cx: int = queue_x[q_head]
                var cy: int = queue_y[q_head]
                q_head += 1
                var gx: int = ux0 + cx
                var gy: int = uy0 + cy
                area += 1
                sum_x += float(gx)
                sum_y += float(gy)
                if gx < r_min_x: r_min_x = gx
                if gx > r_max_x: r_max_x = gx
                if gy < r_min_y: r_min_y = gy
                if gy > r_max_y: r_max_y = gy

                # 4-neighbors
                if cx > 0:
                    var ni: int = cy * uw + (cx - 1)
                    if label_sub[ni] == code and visited[ni] == 0:
                        visited[ni] = 1
                        queue_x.append(cx - 1)
                        queue_y.append(cy)
                if cx + 1 < uw:
                    var ni: int = cy * uw + (cx + 1)
                    if label_sub[ni] == code and visited[ni] == 0:
                        visited[ni] = 1
                        queue_x.append(cx + 1)
                        queue_y.append(cy)
                if cy > 0:
                    var ni: int = (cy - 1) * uw + cx
                    if label_sub[ni] == code and visited[ni] == 0:
                        visited[ni] = 1
                        queue_x.append(cx)
                        queue_y.append(cy - 1)
                if cy + 1 < uh:
                    var ni: int = (cy + 1) * uw + cx
                    if label_sub[ni] == code and visited[ni] == 0:
                        visited[ni] = 1
                        queue_x.append(cx)
                        queue_y.append(cy + 1)

            seq_by_code[code] = int(seq_by_code[code]) + 1
            var cinfo: Dictionary = CATEGORY_INFO[code]
            var cid := String(cinfo.id)
            var pref := "gap" if code == 1 else ("review" if code == 2 else ("bg" if code == 3 else "oob"))
            var reason := _reason_for_code(code, context_limited, oob_clipped_opaque_px)
            regions.append({
                "id": "%s_%02d" % [pref, int(seq_by_code[code])],
                "code": code,
                "category": cid,
                "category_label_vi": String(cinfo.label_vi),
                "area_px": area,
                "bbox": [r_min_x, r_min_y, r_max_x - r_min_x + 1, r_max_y - r_min_y + 1],
                "centroid": [int(round(sum_x / float(area))), int(round(sum_y / float(area)))],
                "reason_vi": reason,
            })

    # Sort regions: highest severity first (gap -> review -> oob -> exposed_bg), then largest area first
    regions.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
        var pa := _sort_priority(int(a.code))
        var pb := _sort_priority(int(b.code))
        if pa != pb:
            return pa < pb
        return int(a.area_px) > int(b.area_px)
    )

    # 8. Build viewport overlay RGBA8 image (only writes inside U for speed!)
    var overlay_img := Image.create_empty(w, h, false, Image.FORMAT_RGBA8)
    var sub_ov := PackedByteArray()
    sub_ov.resize(u_size * 4)
    for yy in range(uh):
        var u_row: int = yy * uw
        for xx in range(uw):
            var uidx: int = u_row + xx
            var code: int = label_sub[uidx]
            if code == CODE_NONE:
                continue
            var is_edge: bool = (
                xx == 0 or xx == uw - 1 or yy == 0 or yy == uh - 1
                or label_sub[uidx - 1] != code
                or label_sub[uidx + 1] != code
                or label_sub[uidx - uw] != code
                or label_sub[uidx + uw] != code
            )
            var cinfo: Dictionary = CATEGORY_INFO[code]
            var rgba: Array = cinfo.overlay_edge if is_edge else cinfo.overlay_fill
            var o4: int = uidx * 4
            sub_ov[o4] = int(rgba[0])
            sub_ov[o4 + 1] = int(rgba[1])
            sub_ov[o4 + 2] = int(rgba[2])
            sub_ov[o4 + 3] = int(rgba[3])
    var sub_ov_im := Image.create_from_data(uw, uh, false, Image.FORMAT_RGBA8, sub_ov)
    overlay_img.blit_rect(sub_ov_im, Rect2i(0, 0, uw, uh), Vector2i(ux0, uy0))

    var preexisting_transparent_px: int = maxi(0, total_px - c0_opaque_px - newly_covered_bg_px)
    var elapsed_ms := snappedf(float(Time.get_ticks_usec() - t0) / 1000.0, 0.01)

    return {
        "ok": true,
        "schema_version": SCHEMA_VERSION,
        "sample_id": String(stack.sample_id),
        "layer_id": String(stack.layer_id),
        "dims": dims,
        "pivot": pivot,
        "pivot_source": pivot_source_label,
        "angle_deg": snappedf(angle_deg, 0.1),
        "alpha_threshold": ALPHA_THRESHOLD,
        "context_limited": context_limited,
        "context_warning_vi": context_warning_vi,
        "visibility_state": {
            "solo_layer_id": solo_id,
            "hidden_layers": hidden_layers.duplicate(),
            "visible_layers": visible_layers,
            "total_layers": total_layers,
        },
        "counts": {
            "possible_missing_joint_gap_px": gap_px,
            "needs_review_px": review_px,
            "newly_exposed_background_px": bg_px,
            "out_of_bounds_edge_px": oob_edge_px,
            "oob_clipped_opaque_px": oob_clipped_opaque_px,
            "clipped_boundary_points": int(render_res.get("clipped_boundary_points", 0)),
            "occluded_by_other_layer_px": occluded_px,
            "preexisting_transparent_px": preexisting_transparent_px,
            "total_newly_exposed_px": gap_px + review_px + bg_px,
        },
        "regions": regions,
        "overlay_image": overlay_img,
        "u_rect": u_rect,
        "label_sub": label_sub,
        "elapsed_ms": elapsed_ms,
    }

static func _sort_priority(code: int) -> int:
    if code == CODE_JOINT_GAP:
        return 0
    if code == CODE_NEEDS_REVIEW:
        return 1
    if code == CODE_OOB_EDGE:
        return 2
    return 3

static func _reason_for_code(code: int, context_limited: bool, oob_px: int) -> String:
    if code == CODE_JOINT_GAP:
        return "Lộ nền ngay tại cung quét chỗ nối gần tâm xoay giữa lớp đang quay và lớp kề tĩnh (không có lớp khác che kín)."
    if code == CODE_NEEDS_REVIEW:
        if context_limited:
            return "Ngữ cảnh lớp chưa đầy đủ (đang ẩn lớp hoặc xem riêng) — không đủ bằng chứng kết luận thiếu, cần người dùng xem xét."
        return "Tách tại chỗ tiếp giáp lớp kề xa tâm xoay (do quay cứng 1 lớp không kéo theo lớp con) — cần xem xét."
    if code == CODE_OOB_EDGE:
        return "Lớp quay chạm và vượt ra ngoài biên khung ảnh nguồn (%d pixel opaque vượt biên)." % oob_px
    return "Vùng vừa lộ nền dọc thân/rìa ngoài lớp khi xoay — thường là khoảng trống tự nhiên khi chi hoặc tà di chuyển."

static func build_export_mask_image(analysis_res: Dictionary) -> Image:
    var dims: Vector2i = analysis_res.dims
    var w: int = dims.x
    var h: int = dims.y
    var out := Image.create_empty(w, h, false, Image.FORMAT_RGBA8)
    var u_rect: Rect2i = analysis_res.get("u_rect", Rect2i())
    var label_sub: PackedByteArray = analysis_res.get("label_sub", PackedByteArray())
    if u_rect.size.x <= 0 or u_rect.size.y <= 0 or label_sub.is_empty():
        return out
    var uw: int = u_rect.size.x
    var uh: int = u_rect.size.y
    var sub_bytes := PackedByteArray()
    sub_bytes.resize(uw * uh * 4)
    for i in range(uw * uh):
        var code: int = label_sub[i]
        if code == CODE_NONE:
            continue
        var rgba: Array = (CATEGORY_INFO[code] as Dictionary).export_rgba
        var o4: int = i * 4
        sub_bytes[o4] = int(rgba[0])
        sub_bytes[o4 + 1] = int(rgba[1])
        sub_bytes[o4 + 2] = int(rgba[2])
        sub_bytes[o4 + 3] = int(rgba[3])
    var sub_im := Image.create_from_data(uw, uh, false, Image.FORMAT_RGBA8, sub_bytes)
    out.blit_rect(sub_im, Rect2i(0, 0, uw, uh), u_rect.position)
    return out

static func _ts_compact() -> String:
    var dt := Time.get_datetime_dict_from_system()
    return "%04d%02d%02d-%02d%02d%02d" % [int(dt.year), int(dt.month), int(dt.day), int(dt.hour), int(dt.minute), int(dt.second)]

static func _ts_iso() -> String:
    var dt := Time.get_datetime_dict_from_system()
    return "%04d-%02d-%02dT%02d:%02d:%02d" % [int(dt.year), int(dt.month), int(dt.day), int(dt.hour), int(dt.minute), int(dt.second)]

static func export_evidence(
    export_root: String,
    analysis_res: Dictionary,
    source_meta: Dictionary = {}
) -> Dictionary:
    if not bool(analysis_res.get("ok", false)):
        return {"ok": false, "error_path": export_root, "error_msg": "Chưa có kết quả phân tích hợp lệ để xuất."}
    if export_root.strip_edges().is_empty():
        return {"ok": false, "error_path": export_root, "error_msg": "Thư mục xuất bằng chứng rỗng."}
    if FileAccess.file_exists(export_root):
        return {"ok": false, "error_path": export_root, "error_msg": "Đường dẫn xuất trỏ tới tệp tin, không phải thư mục."}

    var sid := String(analysis_res.sample_id)
    var lid := String(analysis_res.layer_id)
    var psrc := String(analysis_res.pivot_source)
    var deg_tag := ("%+.1f" % float(analysis_res.angle_deg)).replace("+", "pos").replace("-", "neg").replace(".", "p")
    var ts := _ts_compact()
    var ver_num := 1
    var bundle_id := ""
    var out_dir := ""
    while true:
        bundle_id = "%s-%s-%s-%s-%s-v%03d" % [ts, sid, lid, psrc, deg_tag, ver_num]
        out_dir = export_root.path_join(bundle_id)
        if not DirAccess.dir_exists_absolute(out_dir):
            break
        ver_num += 1
        if ver_num > 9999:
            return {"ok": false, "error_path": export_root, "error_msg": "Không tạo được thư mục xuất mới."}

    var mk_err := DirAccess.make_dir_recursive_absolute(out_dir)
    if mk_err != OK:
        return {"ok": false, "error_path": out_dir, "error_msg": "Không tạo được thư mục xuất (mã %d)." % mk_err}

    var mask_path := out_dir.path_join("gap_mask.png")
    var json_path := out_dir.path_join("gap_analysis.json")
    if FileAccess.file_exists(mask_path) or FileAccess.file_exists(json_path):
        return {"ok": false, "error_path": out_dir, "error_msg": "Từ chối ghi đè tệp bằng chứng đã tồn tại."}

    var mask_img := build_export_mask_image(analysis_res)
    var sv_err := mask_img.save_png(mask_path)
    if sv_err != OK:
        return {"ok": false, "error_path": mask_path, "error_msg": "Không ghi được ảnh mask PNG (mã %d)." % sv_err}
    var mask_sha := FileAccess.get_sha256(mask_path)

    var palette_doc := {}
    for code: int in [CODE_JOINT_GAP, CODE_NEEDS_REVIEW, CODE_EXPOSED_BG, CODE_OOB_EDGE]:
        var ci: Dictionary = CATEGORY_INFO[code]
        palette_doc[String(ci.id)] = {
            "label_vi": String(ci.label_vi),
            "hex": String(ci.hex),
            "rgba": ci.export_rgba,
        }

    var dims: Vector2i = analysis_res.dims
    var piv: Vector2i = analysis_res.pivot
    var regions_clean: Array[Dictionary] = []
    for r: Dictionary in (analysis_res.regions as Array):
        regions_clean.append({
            "id": String(r.id),
            "category": String(r.category),
            "category_label_vi": String(r.category_label_vi),
            "area_px": int(r.area_px),
            "bbox": r.bbox,
            "centroid": r.centroid,
            "reason_vi": String(r.reason_vi),
        })

    var payload := {
        "schema_version": SCHEMA_VERSION,
        "export_id": bundle_id,
        "created_at": _ts_iso(),
        "source": {
            "asset_type": String(source_meta.get("asset_type", "character")),
            "sample_id": sid,
            "source_id": String(source_meta.get("source_id", "")),
            "metadata_sha256": String(source_meta.get("metadata_sha256", "")),
            "source_dir": String(source_meta.get("source_dir", "")),
        },
        "dims": [dims.x, dims.y],
        "alpha_convention": {
            "threshold": ALPHA_THRESHOLD,
            "rule": "alpha > 0 là có nội dung, alpha == 0 là nền trong suốt (RGBA8, hệ tọa độ ảnh nguồn +X phải, +Y xuống)",
        },
        "layer_id": lid,
        "pivot": [piv.x, piv.y],
        "pivot_source": psrc,
        "angle_deg": float(analysis_res.angle_deg),
        "context_limited": bool(analysis_res.context_limited),
        "context_warning_vi": String(analysis_res.context_warning_vi),
        "visibility_state": analysis_res.visibility_state,
        "palette": palette_doc,
        "counts": analysis_res.counts,
        "regions": regions_clean,
        "mask_rel_path": "gap_mask.png",
        "mask_sha256": mask_sha,
        "elapsed_ms": float(analysis_res.elapsed_ms),
        "scope_note": "Bằng chứng phân tích vùng có thể thiếu khi quay cứng 1 lớp. Không tự tô, không sửa mask gốc, không đổi lịch sử điểm xoay hay benchmark M1-05.",
    }

    var f := FileAccess.open(json_path, FileAccess.WRITE)
    if f == null:
        return {"ok": false, "error_path": json_path, "error_msg": "Không mở được tệp gap_analysis.json để ghi."}
    f.store_string(JSON.stringify(payload, "  ") + "\n")
    f.close()

    return {
        "ok": true,
        "export_id": bundle_id,
        "out_dir": out_dir,
        "mask_path": mask_path,
        "json_path": json_path,
        "mask_sha256": mask_sha,
    }
