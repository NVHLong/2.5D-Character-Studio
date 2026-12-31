class_name StudioLayerPaintWorkspace
extends RefCounted

# Quan ly ve bo sung (RGBA) va chinh mask khong pha huy theo tung lop (M1.5-06) — 100% CPU ngoai tuyen:
# - Tach rieng hoan toan khoi anh nguon chuan M1:
#   + paint_img (RGBA8): luu rieng net ve bo sung cua nguoi dung (ve duoc ngoai alpha cu trong bien canvas).
#   + mask_img  (RGBA8 voi R=G=B=A=mask_val, mac dinh 255): he so alpha khong pha huy ap dung rieng cho pixel nguon.
# - Cong cu:
#   + brush       : Co mau RGBA (ho tro alpha ban trong suot Porter-Duff Source-Over).
#   + eraser      : Tay CHI net ve bo sung (KHONG an/xoa pixel nguon chuan!).
#   + mask_hide   : Co mask an pixel nguon khong pha huy (giam mask_val -> 0).
#   + mask_reveal : Co mask hien lai pixel nguon nguyen ven (tang mask_val -> 255).
#   + eyedropper  : Hut mau tu anh nhan vat sach (khong bao gom mau lop phu chu giai hay vung goi y).
# - Hoan tac / lam lai theo tung net (atomic stroke), huy net dang keo, dat lai 1 lop.
# - Luu phien ban di dong (studio-layer-paint.v1) bang duong dan tuong doi + SHA-256, xac thuc chat truoc khi nap.

const SCHEMA_VERSION := "studio-layer-paint.v1"
const DEFAULT_STORAGE_REL := "runs/studio-layer-paint"
const MAX_UNDO_STEPS := 30

var sessions: Dictionary = {} # sample_id -> Dictionary

static func _sha256_bytes(bytes: PackedByteArray) -> String:
    var ctx := HashingContext.new()
    ctx.start(HashingContext.HASH_SHA256)
    ctx.update(bytes)
    return ctx.finish().hex_encode()

static func _ts_compact() -> String:
    var dt := Time.get_datetime_dict_from_system()
    return "%04d%02d%02d-%02d%02d%02d" % [int(dt.year), int(dt.month), int(dt.day), int(dt.hour), int(dt.minute), int(dt.second)]

static func _ts_iso() -> String:
    var dt := Time.get_datetime_dict_from_system()
    return "%04d-%02d-%02dT%02d:%02d:%02d" % [int(dt.year), int(dt.month), int(dt.day), int(dt.hour), int(dt.minute), int(dt.second)]

static func _is_safe_rel_path(rel: String) -> bool:
    if rel.is_empty():
        return false
    if rel.is_absolute_path() or rel.begins_with("/") or rel.begins_with("\\") or rel.find(":") >= 0:
        return false
    if rel.find("..") >= 0:
        return false
    return true

static func _make_full_mask_bytes(total_px: int) -> PackedByteArray:
    var b := PackedByteArray()
    b.resize(total_px)
    b.fill(255)
    return b

static func _make_empty_paint_bytes(total_px: int) -> PackedByteArray:
    var b := PackedByteArray()
    b.resize(total_px * 4)
    return b

static func _create_clean_layer_state(layer_item: Dictionary, dims: Vector2i) -> Dictionary:
    var base_im: Image = layer_item.image
    var base_bytes := base_im.get_data()
    return {
        "layer_id": String(layer_item.id),
        "label": String(layer_item.get("label", String(layer_item.id))),
        "base_img": base_im,
        "base_bytes": base_bytes,
        "paint_bytes": PackedByteArray(), # lazy-allocated on first edit to keep memory tiny
        "mask_bytes": PackedByteArray(),  # lazy-allocated (empty == all 255)
        "effective_img": base_im,
        "has_edits": false,
        "painted_px": 0,
        "masked_px": 0,
        "revision": 0,
        "dims": dims,
    }

static func _recompute_layer_counts_and_effective(ls: Dictionary, dirty_rect: Rect2i = Rect2i()) -> void:
    var dims: Vector2i = ls.dims
    var w: int = dims.x
    var h: int = dims.y
    var total_px: int = w * h
    var pb: PackedByteArray = ls.paint_bytes
    var mb: PackedByteArray = ls.mask_bytes
    var bb: PackedByteArray = ls.base_bytes

    if pb.is_empty() and mb.is_empty():
        ls.has_edits = false
        ls.painted_px = 0
        ls.masked_px = 0
        ls.effective_img = ls.base_img
        ls.revision = int(ls.revision) + 1
        return

    var painted_n: int = 0
    var masked_n: int = 0
    var has_pb: bool = not pb.is_empty()
    var has_mb: bool = not mb.is_empty()

    # Check if full recompute or incremental rect recompute
    var use_sub: bool = (dirty_rect.size.x > 0 and dirty_rect.size.y > 0 and ls.effective_img != null and ls.effective_img != ls.base_img)
    var eff_bytes: PackedByteArray = (ls.effective_img as Image).get_data() if use_sub else bb.duplicate()

    var x0: int = clampi(dirty_rect.position.x, 0, w - 1) if use_sub else 0
    var y0: int = clampi(dirty_rect.position.y, 0, h - 1) if use_sub else 0
    var x1: int = clampi(dirty_rect.end.x - 1, 0, w - 1) if use_sub else (w - 1)
    var y1: int = clampi(dirty_rect.end.y - 1, 0, h - 1) if use_sub else (h - 1)

    for y in range(y0, y1 + 1):
        var row_i: int = y * w
        for x in range(x0, x1 + 1):
            var i: int = row_i + x
            var o4: int = i * 4
            var mval: int = mb[i] if has_mb else 255
            var br: int = bb[o4]
            var bg: int = bb[o4 + 1]
            var bbl: int = bb[o4 + 2]
            var ba: int = bb[o4 + 3]
            var sa: int = (ba * mval + 127) / 255 if mval < 255 else ba

            var pa: int = pb[o4 + 3] if has_pb else 0
            if pa == 0:
                eff_bytes[o4] = br
                eff_bytes[o4 + 1] = bg
                eff_bytes[o4 + 2] = bbl
                eff_bytes[o4 + 3] = sa
            elif pa == 255 or sa == 0:
                eff_bytes[o4] = pb[o4]
                eff_bytes[o4 + 1] = pb[o4 + 1]
                eff_bytes[o4 + 2] = pb[o4 + 2]
                eff_bytes[o4 + 3] = pa
            else:
                var paf := float(pa) / 255.0
                var saf := float(sa) / 255.0
                var out_a := paf + saf * (1.0 - paf)
                var inv_a := 1.0 / maxf(out_a, 0.0001)
                eff_bytes[o4] = clampi(int(round((float(pb[o4]) * paf + float(br) * saf * (1.0 - paf)) * inv_a)), 0, 255)
                eff_bytes[o4 + 1] = clampi(int(round((float(pb[o4 + 1]) * paf + float(bg) * saf * (1.0 - paf)) * inv_a)), 0, 255)
                eff_bytes[o4 + 2] = clampi(int(round((float(pb[o4 + 2]) * paf + float(bbl) * saf * (1.0 - paf)) * inv_a)), 0, 255)
                eff_bytes[o4 + 3] = clampi(int(round(out_a * 255.0)), 0, 255)

    # Exact painted & masked pixel counts across the layer
    for i in range(total_px):
        if has_pb and pb[i * 4 + 3] > 0:
            painted_n += 1
        if has_mb and mb[i] < 255:
            masked_n += 1

    if painted_n == 0 and masked_n == 0:
        ls.paint_bytes = PackedByteArray()
        ls.mask_bytes = PackedByteArray()
        ls.has_edits = false
        ls.painted_px = 0
        ls.masked_px = 0
        ls.effective_img = ls.base_img
    else:
        if painted_n == 0:
            ls.paint_bytes = PackedByteArray()
        if masked_n == 0:
            ls.mask_bytes = PackedByteArray()
        ls.has_edits = true
        ls.painted_px = painted_n
        ls.masked_px = masked_n
        ls.effective_img = Image.create_from_data(w, h, false, Image.FORMAT_RGBA8, eff_bytes)
    ls.revision = int(ls.revision) + 1

func _compute_fingerprint(sess: Dictionary) -> String:
    var ctx := HashingContext.new()
    ctx.start(HashingContext.HASH_SHA256)
    ctx.update(("%s|%s|%s\n" % [String(sess.sample_id), String(sess.source_id), String(sess.metadata_sha256)]).to_utf8_buffer())
    var layers_dict: Dictionary = sess.layers
    for lid: String in (sess.layer_order as Array):
        var ls: Dictionary = layers_dict[lid]
        if not bool(ls.has_edits):
            continue
        ctx.update(("L:%s\n" % lid).to_utf8_buffer())
        var pb: PackedByteArray = ls.paint_bytes
        if not pb.is_empty():
            ctx.update("P:".to_utf8_buffer())
            ctx.update(pb)
        var mb: PackedByteArray = ls.mask_bytes
        if not mb.is_empty():
            ctx.update("M:".to_utf8_buffer())
            ctx.update(mb)
    return ctx.finish().hex_encode()

func _snapshot_saved_state(sess: Dictionary) -> Dictionary:
    var snap := {}
    var layers_dict: Dictionary = sess.layers
    for lid: String in (sess.layer_order as Array):
        var ls: Dictionary = layers_dict[lid]
        if bool(ls.has_edits):
            snap[lid] = {
                "paint_bytes": (ls.paint_bytes as PackedByteArray).duplicate(),
                "mask_bytes": (ls.mask_bytes as PackedByteArray).duplicate(),
            }
    return snap

func _restore_saved_state(sess: Dictionary, snap: Dictionary) -> void:
    var layers_dict: Dictionary = sess.layers
    for lid: String in (sess.layer_order as Array):
        var ls: Dictionary = layers_dict[lid]
        if snap.has(lid):
            var e: Dictionary = snap[lid]
            ls.paint_bytes = (e.paint_bytes as PackedByteArray).duplicate()
            ls.mask_bytes = (e.mask_bytes as PackedByteArray).duplicate()
        else:
            ls.paint_bytes = PackedByteArray()
            ls.mask_bytes = PackedByteArray()
        _recompute_layer_counts_and_effective(ls)

func init_sample(static_data: Dictionary, asset_type: String = "character") -> Dictionary:
    var sample_id := String(static_data.get("sample_id", ""))
    var source_id := String(static_data.get("source_id", ""))
    var meta_sha := String(static_data.get("metadata_sha256", ""))

    if sessions.has(sample_id):
        var ex: Dictionary = sessions[sample_id]
        if String(ex.source_id) == source_id and String(ex.metadata_sha256) == meta_sha:
            return ex

    var dims: Vector2i = static_data.dims
    var layers_dict := {}
    var layer_order: Array[String] = []
    for item: Dictionary in (static_data.layers as Array):
        var lid := String(item.id)
        layer_order.append(lid)
        layers_dict[lid] = _create_clean_layer_state(item, dims)

    var sess := {
        "asset_type": asset_type,
        "sample_id": sample_id,
        "source_id": source_id,
        "metadata_sha256": meta_sha,
        "dims": dims,
        "layer_order": layer_order,
        "layers": layers_dict,
        "undo_stack": [] as Array[Dictionary],
        "redo_stack": [] as Array[Dictionary],
        "active_stroke": {},
        "loaded_path": "",
        "loaded_version_id": "",
        "saved_snapshot": {},
        "saved_fingerprint": "",
    }
    sess.saved_fingerprint = _compute_fingerprint(sess)
    sess.saved_snapshot = _snapshot_saved_state(sess)
    sessions[sample_id] = sess
    return sess

func has_session(sample_id: String) -> bool:
    return sessions.has(sample_id)

func get_session(sample_id: String) -> Dictionary:
    return sessions.get(sample_id, {})

func is_dirty(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    return _compute_fingerprint(sess) != String(sess.saved_fingerprint)

func get_dirty_sample_ids() -> Array[String]:
    var out: Array[String] = []
    for preferred: String in ["front", "crossed"]:
        if sessions.has(preferred) and is_dirty(preferred):
            out.append(preferred)
    for sid_v: Variant in sessions.keys():
        var sid := String(sid_v)
        if not out.has(sid) and is_dirty(sid):
            out.append(sid)
    return out

func has_any_dirty() -> bool:
    return not get_dirty_sample_ids().is_empty()

func has_any_edits_in_sample(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    var layers_dict: Dictionary = (sessions[sample_id] as Dictionary).layers
    for lid: Variant in layers_dict.keys():
        if bool((layers_dict[lid] as Dictionary).has_edits):
            return true
    return false

func get_edited_layer_ids(sample_id: String) -> Array[String]:
    var out: Array[String] = []
    if not sessions.has(sample_id):
        return out
    var sess: Dictionary = sessions[sample_id]
    for lid: String in (sess.layer_order as Array):
        if bool((sess.layers[lid] as Dictionary).has_edits):
            out.append(lid)
    return out

func get_layer_state(sample_id: String, layer_id: String) -> Dictionary:
    if not sessions.has(sample_id):
        return {}
    var layers_dict: Dictionary = (sessions[sample_id] as Dictionary).layers
    return layers_dict.get(layer_id, {})

func get_effective_layer_image(sample_id: String, layer_id: String) -> Image:
    var ls := get_layer_state(sample_id, layer_id)
    if ls.is_empty():
        return null
    return ls.effective_img as Image

func get_layer_revision(sample_id: String, layer_id: String) -> int:
    var ls := get_layer_state(sample_id, layer_id)
    if ls.is_empty():
        return 0
    return int(ls.revision)

func can_undo(sample_id: String) -> bool:
    return sessions.has(sample_id) and not ((sessions[sample_id] as Dictionary).undo_stack as Array).is_empty()

func can_redo(sample_id: String) -> bool:
    return sessions.has(sample_id) and not ((sessions[sample_id] as Dictionary).redo_stack as Array).is_empty()

func discard_unsaved_changes(sample_id: String) -> void:
    if not sessions.has(sample_id):
        return
    var sess: Dictionary = sessions[sample_id]
    sess.active_stroke = {}
    _restore_saved_state(sess, sess.saved_snapshot as Dictionary)
    (sess.undo_stack as Array).clear()
    (sess.redo_stack as Array).clear()

func discard_all_dirty_changes() -> void:
    for sid: String in get_dirty_sample_ids():
        discard_unsaved_changes(sid)

# --- Brush / Eraser / Mask Continuous Stroke Engine ---
func _apply_dab(ls: Dictionary, cx: int, cy: int, tool_id: String, color: Color, radius: int, opacity: float) -> Rect2i:
    var dims: Vector2i = ls.dims
    var w: int = dims.x
    var h: int = dims.y
    var total_px: int = w * h
    var r: int = maxi(1, radius)
    var r_sq: float = float(r * r)
    var x0: int = clampi(cx - r, 0, w - 1)
    var y0: int = clampi(cy - r, 0, h - 1)
    var x1: int = clampi(cx + r, 0, w - 1)
    var y1: int = clampi(cy + r, 0, h - 1)
    if x1 < x0 or y1 < y0:
        return Rect2i()

    var eff_op: float = clampf(opacity, 0.02, 1.0)
    if tool_id == "brush":
        if (ls.paint_bytes as PackedByteArray).is_empty():
            ls.paint_bytes = _make_empty_paint_bytes(total_px)
        var pb: PackedByteArray = ls.paint_bytes
        var sr: float = clampf(color.r, 0.0, 1.0) * 255.0
        var sg: float = clampf(color.g, 0.0, 1.0) * 255.0
        var sb: float = clampf(color.b, 0.0, 1.0) * 255.0
        var sa_f: float = clampf(color.a * eff_op, 0.0, 1.0)
        if sa_f <= 0.0:
            return Rect2i()
        for y in range(y0, y1 + 1):
            var dy := float(y - cy)
            var row_i: int = y * w
            for x in range(x0, x1 + 1):
                var dx := float(x - cx)
                if dx * dx + dy * dy > r_sq:
                    continue
                var o4: int = (row_i + x) * 4
                var da_f := float(pb[o4 + 3]) / 255.0
                if sa_f >= 0.999 or da_f <= 0.0001:
                    pb[o4] = clampi(int(round(sr)), 0, 255)
                    pb[o4 + 1] = clampi(int(round(sg)), 0, 255)
                    pb[o4 + 2] = clampi(int(round(sb)), 0, 255)
                    pb[o4 + 3] = clampi(int(round(sa_f * 255.0)), 0, 255)
                else:
                    var out_a := sa_f + da_f * (1.0 - sa_f)
                    var inv_a := 1.0 / maxf(out_a, 0.0001)
                    pb[o4] = clampi(int(round((sr * sa_f + float(pb[o4]) * da_f * (1.0 - sa_f)) * inv_a)), 0, 255)
                    pb[o4 + 1] = clampi(int(round((sg * sa_f + float(pb[o4 + 1]) * da_f * (1.0 - sa_f)) * inv_a)), 0, 255)
                    pb[o4 + 2] = clampi(int(round((sb * sa_f + float(pb[o4 + 2]) * da_f * (1.0 - sa_f)) * inv_a)), 0, 255)
                    pb[o4 + 3] = clampi(int(round(out_a * 255.0)), 0, 255)
        ls.paint_bytes = pb
    elif tool_id == "eraser":
        # Strictly erases ONLY added paint strokes — NEVER hides or alters source pixels/mask!
        if (ls.paint_bytes as PackedByteArray).is_empty():
            return Rect2i()
        var pb: PackedByteArray = ls.paint_bytes
        var keep_ratio := 1.0 - eff_op
        for y in range(y0, y1 + 1):
            var dy := float(y - cy)
            var row_i: int = y * w
            for x in range(x0, x1 + 1):
                var dx := float(x - cx)
                if dx * dx + dy * dy > r_sq:
                    continue
                var o4: int = (row_i + x) * 4
                var cur_a: int = pb[o4 + 3]
                if cur_a == 0:
                    continue
                var na: int = 0 if eff_op >= 0.999 else int(floor(float(cur_a) * keep_ratio))
                pb[o4 + 3] = na
                if na == 0:
                    pb[o4] = 0
                    pb[o4 + 1] = 0
                    pb[o4 + 2] = 0
        ls.paint_bytes = pb
    elif tool_id == "mask_hide":
        # Non-destructive hide on canonical source layer alpha
        if (ls.mask_bytes as PackedByteArray).is_empty():
            ls.mask_bytes = _make_full_mask_bytes(total_px)
        var mb: PackedByteArray = ls.mask_bytes
        var step_dec: int = 255 if eff_op >= 0.999 else maxi(1, int(round(eff_op * 255.0)))
        for y in range(y0, y1 + 1):
            var dy := float(y - cy)
            var row_i: int = y * w
            for x in range(x0, x1 + 1):
                var dx := float(x - cx)
                if dx * dx + dy * dy > r_sq:
                    continue
                var i: int = row_i + x
                mb[i] = maxi(0, mb[i] - step_dec)
        ls.mask_bytes = mb
    elif tool_id == "mask_reveal":
        # Non-destructive reveal back to 255
        if (ls.mask_bytes as PackedByteArray).is_empty():
            return Rect2i()
        var mb: PackedByteArray = ls.mask_bytes
        var step_inc: int = 255 if eff_op >= 0.999 else maxi(1, int(round(eff_op * 255.0)))
        for y in range(y0, y1 + 1):
            var dy := float(y - cy)
            var row_i: int = y * w
            for x in range(x0, x1 + 1):
                var dx := float(x - cx)
                if dx * dx + dy * dy > r_sq:
                    continue
                var i: int = row_i + x
                mb[i] = mini(255, mb[i] + step_inc)
        ls.mask_bytes = mb

    return Rect2i(x0, y0, x1 - x0 + 1, y1 - y0 + 1)

func begin_stroke(sample_id: String, layer_id: String, tool_id: String, pixel: Vector2i, color: Color, radius: int, opacity: float) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    var layers_dict: Dictionary = sess.layers
    if not layers_dict.has(layer_id):
        return false
    var ls: Dictionary = layers_dict[layer_id]
    sess.active_stroke = {
        "layer_id": layer_id,
        "tool_id": tool_id,
        "color": color,
        "radius": maxi(1, radius),
        "opacity": clampf(opacity, 0.02, 1.0),
        "last_pt": pixel,
        "before_paint": (ls.paint_bytes as PackedByteArray).duplicate(),
        "before_mask": (ls.mask_bytes as PackedByteArray).duplicate(),
        "touched_any": false,
    }
    var dr := _apply_dab(ls, pixel.x, pixel.y, tool_id, color, maxi(1, radius), clampf(opacity, 0.02, 1.0))
    if dr.size.x > 0 and dr.size.y > 0:
        (sess.active_stroke as Dictionary).touched_any = true
        _recompute_layer_counts_and_effective(ls, dr)
    return true

func continue_stroke(sample_id: String, to_pixel: Vector2i) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    var st: Dictionary = sess.active_stroke
    if st.is_empty():
        return false
    var ls: Dictionary = sess.layers[String(st.layer_id)]
    var from_pt: Vector2i = st.last_pt
    if to_pixel == from_pt:
        return false
    var radius: int = int(st.radius)
    var opacity: float = float(st.opacity)
    var tool_id := String(st.tool_id)
    var col: Color = st.color

    var dist := Vector2(to_pixel - from_pt).length()
    var step_px := maxf(1.0, float(radius) * 0.35)
    var steps: int = maxi(1, int(ceil(dist / step_px)))
    var union_rect := Rect2i()
    for si in range(1, steps + 1):
        var frac := float(si) / float(steps)
        var ix: int = int(round(lerpf(float(from_pt.x), float(to_pixel.x), frac)))
        var iy: int = int(round(lerpf(float(from_pt.y), float(to_pixel.y), frac)))
        var dr := _apply_dab(ls, ix, iy, tool_id, col, radius, opacity)
        if dr.size.x > 0 and dr.size.y > 0:
            union_rect = dr if union_rect.size.x <= 0 else union_rect.merge(dr)
    st.last_pt = to_pixel
    if union_rect.size.x > 0 and union_rect.size.y > 0:
        st.touched_any = true
        _recompute_layer_counts_and_effective(ls, union_rect)
        return true
    return false

func end_stroke(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    var st: Dictionary = sess.active_stroke
    sess.active_stroke = {}
    if st.is_empty():
        return false
    var lid := String(st.layer_id)
    var ls: Dictionary = sess.layers[lid]
    var before_p: PackedByteArray = st.before_paint
    var before_m: PackedByteArray = st.before_mask
    var after_p: PackedByteArray = (ls.paint_bytes as PackedByteArray).duplicate()
    var after_m: PackedByteArray = (ls.mask_bytes as PackedByteArray).duplicate()
    if before_p == after_p and before_m == after_m:
        return false
    var undo_st: Array = sess.undo_stack
    undo_st.append({
        "layer_id": lid,
        "tool_id": String(st.tool_id),
        "before_paint": before_p,
        "before_mask": before_m,
        "after_paint": after_p,
        "after_mask": after_m,
    })
    while undo_st.size() > MAX_UNDO_STEPS:
        undo_st.pop_front()
    (sess.redo_stack as Array).clear()
    return true

func cancel_stroke(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    var st: Dictionary = sess.active_stroke
    sess.active_stroke = {}
    if st.is_empty():
        return false
    var ls: Dictionary = sess.layers[String(st.layer_id)]
    ls.paint_bytes = (st.before_paint as PackedByteArray).duplicate()
    ls.mask_bytes = (st.before_mask as PackedByteArray).duplicate()
    _recompute_layer_counts_and_effective(ls)
    return true

func is_stroke_active(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    return not ((sessions[sample_id] as Dictionary).active_stroke as Dictionary).is_empty()

func undo(sample_id: String) -> String:
    if not can_undo(sample_id):
        return ""
    var sess: Dictionary = sessions[sample_id]
    var undo_st: Array = sess.undo_stack
    var entry: Dictionary = undo_st.pop_back()
    var lid := String(entry.layer_id)
    var ls: Dictionary = sess.layers[lid]
    ls.paint_bytes = (entry.before_paint as PackedByteArray).duplicate()
    ls.mask_bytes = (entry.before_mask as PackedByteArray).duplicate()
    _recompute_layer_counts_and_effective(ls)
    (sess.redo_stack as Array).append(entry)
    return lid

func redo(sample_id: String) -> String:
    if not can_redo(sample_id):
        return ""
    var sess: Dictionary = sessions[sample_id]
    var redo_st: Array = sess.redo_stack
    var entry: Dictionary = redo_st.pop_back()
    var lid := String(entry.layer_id)
    var ls: Dictionary = sess.layers[lid]
    ls.paint_bytes = (entry.after_paint as PackedByteArray).duplicate()
    ls.mask_bytes = (entry.after_mask as PackedByteArray).duplicate()
    _recompute_layer_counts_and_effective(ls)
    (sess.undo_stack as Array).append(entry)
    return lid

func reset_layer(sample_id: String, layer_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    if not (sess.layers as Dictionary).has(layer_id):
        return false
    var ls: Dictionary = sess.layers[layer_id]
    if not bool(ls.has_edits):
        return false
    var before_p: PackedByteArray = (ls.paint_bytes as PackedByteArray).duplicate()
    var before_m: PackedByteArray = (ls.mask_bytes as PackedByteArray).duplicate()
    ls.paint_bytes = PackedByteArray()
    ls.mask_bytes = PackedByteArray()
    _recompute_layer_counts_and_effective(ls)
    var undo_st: Array = sess.undo_stack
    undo_st.append({
        "layer_id": layer_id,
        "tool_id": "reset_layer",
        "before_paint": before_p,
        "before_mask": before_m,
        "after_paint": PackedByteArray(),
        "after_mask": PackedByteArray(),
    })
    while undo_st.size() > MAX_UNDO_STEPS:
        undo_st.pop_front()
    (sess.redo_stack as Array).clear()
    return true

# --- Portable Versioned Save & Strict Load ---
func save_new_version(storage_root: String, sample_id: String) -> Dictionary:
    if not sessions.has(sample_id):
        return {"ok": false, "error_path": storage_root, "error_msg": "Chưa có phiên vẽ lớp cho mẫu '%s'." % sample_id}
    if FileAccess.file_exists(storage_root):
        return {"ok": false, "error_path": storage_root, "error_msg": "Đường dẫn lưu bản vẽ lớp trỏ tới tệp tin, không phải thư mục."}
    var sess: Dictionary = sessions[sample_id]
    var ts := _ts_compact()
    var ver_num := 1
    var version_id := ""
    var version_dir := ""
    while true:
        version_id = "%s-%s-paint-v%03d" % [ts, sample_id, ver_num]
        version_dir = storage_root.path_join(version_id)
        if not DirAccess.dir_exists_absolute(version_dir):
            break
        ver_num += 1
        if ver_num > 9999:
            return {"ok": false, "error_path": storage_root, "error_msg": "Không tạo được thư mục phiên bản vẽ mới."}

    var layers_dir := version_dir.path_join("layers")
    var mk_err := DirAccess.make_dir_recursive_absolute(layers_dir)
    if mk_err != OK:
        return {"ok": false, "error_path": layers_dir, "error_msg": "Không tạo được thư mục layers (mã %d)." % mk_err}

    var json_path := version_dir.path_join("layer_paint.json")
    if FileAccess.file_exists(json_path):
        return {"ok": false, "error_path": json_path, "error_msg": "Từ chối ghi đè tệp phiên bản vẽ đã tồn tại."}

    var dims: Vector2i = sess.dims
    var w: int = dims.x
    var h: int = dims.y
    var edited_arr: Array[Dictionary] = []

    for lid: String in (sess.layer_order as Array):
        var ls: Dictionary = sess.layers[lid]
        if not bool(ls.has_edits):
            continue
        var p_rel := ""
        var p_sha := ""
        var pb: PackedByteArray = ls.paint_bytes
        if not pb.is_empty():
            p_rel = "layers/%s_paint.png" % lid
            var p_abs := version_dir.path_join(p_rel)
            var p_im := Image.create_from_data(w, h, false, Image.FORMAT_RGBA8, pb)
            var p_err := p_im.save_png(p_abs)
            if p_err != OK:
                return {"ok": false, "error_path": p_abs, "error_msg": "Không lưu được ảnh nét vẽ lớp '%s' (mã %d)." % [lid, p_err]}
            p_sha = FileAccess.get_sha256(p_abs)

        var m_rel := ""
        var m_sha := ""
        var mb: PackedByteArray = ls.mask_bytes
        if not mb.is_empty():
            m_rel = "layers/%s_mask.png" % lid
            var m_abs := version_dir.path_join(m_rel)
            # Store grayscale mask as RGBA8 (R=G=B=A=mval) for lossless universal PNG inspection
            var m_rgba := PackedByteArray()
            m_rgba.resize(w * h * 4)
            for i in range(w * h):
                var mv: int = mb[i]
                var o4: int = i * 4
                m_rgba[o4] = mv
                m_rgba[o4 + 1] = mv
                m_rgba[o4 + 2] = mv
                m_rgba[o4 + 3] = 255
            var m_im := Image.create_from_data(w, h, false, Image.FORMAT_RGBA8, m_rgba)
            var m_err := m_im.save_png(m_abs)
            if m_err != OK:
                return {"ok": false, "error_path": m_abs, "error_msg": "Không lưu được ảnh mask lớp '%s' (mã %d)." % [lid, m_err]}
            m_sha = FileAccess.get_sha256(m_abs)

        var eff_sha := _sha256_bytes((ls.effective_img as Image).get_data())
        edited_arr.append({
            "layer_id": lid,
            "label_vi": String(ls.label),
            "paint_rel_path": p_rel,
            "paint_sha256": p_sha,
            "mask_rel_path": m_rel,
            "mask_sha256": m_sha,
            "painted_px": int(ls.painted_px),
            "masked_px": int(ls.masked_px),
            "effective_rgba_sha256": eff_sha,
        })

    var payload := {
        "schema_version": SCHEMA_VERSION,
        "version_id": version_id,
        "created_at": _ts_iso(),
        "asset_type": String(sess.get("asset_type", "character")),
        "sample_id": sample_id,
        "source_id": String(sess.source_id),
        "metadata_sha256": String(sess.metadata_sha256),
        "dims": [w, h],
        "coordinate_space": "canonical_0deg_source_pixels",
        "edited_layers": edited_arr,
        "scope_note": "Bản vẽ bổ sung và chỉnh mask không phá hủy tách riêng khỏi ảnh nguồn M1. M1-04 và M1-05 chỉ áp dụng cho ảnh chuẩn.",
    }

    var f := FileAccess.open(json_path, FileAccess.WRITE)
    if f == null:
        return {"ok": false, "error_path": json_path, "error_msg": "Không mở được tệp layer_paint.json để ghi."}
    f.store_string(JSON.stringify(payload, "  ") + "\n")
    f.close()

    sess.loaded_path = json_path
    sess.loaded_version_id = version_id
    sess.saved_fingerprint = _compute_fingerprint(sess)
    sess.saved_snapshot = _snapshot_saved_state(sess)
    return {
        "ok": true,
        "kind": "layer_paint",
        "asset_type": String(sess.get("asset_type", "character")),
        "sample_id": sample_id,
        "version_id": version_id,
        "path": json_path,
        "version_dir": version_dir,
        "edited_count": edited_arr.size(),
    }

func save_all_dirty_versions(storage_root: String) -> Dictionary:
    var dirty_ids := get_dirty_sample_ids()
    var saved: Array[Dictionary] = []
    for sid: String in dirty_ids:
        var res := save_new_version(storage_root, sid)
        if not bool(res.ok):
            return {
                "ok": false,
                "failed_sample": sid,
                "error_path": String(res.get("error_path", storage_root)),
                "error_msg": "Lưu bản vẽ lớp mẫu '%s' thất bại: %s" % [sid, String(res.get("error_msg", ""))],
                "saved": saved,
            }
        saved.append({
            "kind": "layer_paint",
            "asset_type": String(res.asset_type),
            "sample_id": sid,
            "version_id": String(res.version_id),
            "path": String(res.path),
        })
    return {"ok": true, "saved": saved}

static func _load_png_strict(file_path: String, expected_dims: Vector2i, expected_sha: String) -> Dictionary:
    if not FileAccess.file_exists(file_path):
        return {"ok": false, "error_msg": "Không tìm thấy tệp PNG '%s'." % file_path}
    var raw := FileAccess.get_file_as_bytes(file_path)
    if raw.size() < 12 or not (raw[0] == 0x89 and raw[1] == 0x50 and raw[2] == 0x4E and raw[3] == 0x47):
        return {"ok": false, "error_msg": "Tệp '%s' không phải PNG hợp lệ." % file_path}
    var actual_sha := FileAccess.get_sha256(file_path)
    if not expected_sha.is_empty() and actual_sha.to_lower() != expected_sha.to_lower():
        return {"ok": false, "error_msg": "Mã băm SHA-256 tệp '%s' không khớp bản lưu." % file_path}
    var im := Image.new()
    var err := im.load(file_path)
    if err != OK or im.is_empty():
        return {"ok": false, "error_msg": "Không giải mã được PNG '%s' (mã %d)." % [file_path, err]}
    im.convert(Image.FORMAT_RGBA8)
    if im.get_size() != expected_dims:
        return {"ok": false, "error_msg": "Kích thước '%s' (%s) không khớp ảnh nguồn (%s)." % [file_path, str(im.get_size()), str(expected_dims)]}
    return {"ok": true, "image": im, "sha256": actual_sha}

func validate_paint_file(json_path: String, sample_id: String, expected_asset_type: String = "character") -> Dictionary:
    if not sessions.has(sample_id):
        return {"ok": false, "error_path": json_path, "error_fields": ["<session>"], "error_msg": "Chưa nạp dữ liệu nguồn cho mẫu '%s'." % sample_id}
    if not FileAccess.file_exists(json_path):
        return {"ok": false, "error_path": json_path, "error_fields": ["<file>"], "error_msg": "Không tìm thấy tệp bản vẽ lớp."}
    var txt := FileAccess.get_file_as_string(json_path)
    if txt.strip_edges().is_empty():
        return {"ok": false, "error_path": json_path, "error_fields": ["<json>"], "error_msg": "Tệp JSON bản vẽ rỗng."}
    var parsed: Variant = JSON.parse_string(txt)
    if typeof(parsed) != TYPE_DICTIONARY:
        return {"ok": false, "error_path": json_path, "error_fields": ["<json>"], "error_msg": "JSON bản vẽ hỏng hoặc không phải đối tượng."}

    var doc: Dictionary = parsed
    var sess: Dictionary = sessions[sample_id]
    var dims: Vector2i = sess.dims
    var err_fields: Array[String] = []
    var err_msgs: Array[String] = []
    var add_e := func(fn: String, m: String):
        if not err_fields.has(fn):
            err_fields.append(fn)
        err_msgs.append("%s: %s" % [fn, m])

    if not doc.has("schema_version") or typeof(doc.schema_version) != TYPE_STRING or String(doc.schema_version) != SCHEMA_VERSION:
        add_e.call("schema_version", "thiếu hoặc sai phiên bản lược đồ (cần %s)" % SCHEMA_VERSION)
    var ver_id := ""
    if not doc.has("version_id") or typeof(doc.version_id) != TYPE_STRING or String(doc.version_id).strip_edges().is_empty():
        add_e.call("version_id", "thiếu version_id")
    else:
        ver_id = String(doc.version_id).strip_edges()
    if not doc.has("asset_type") or typeof(doc.asset_type) != TYPE_STRING or String(doc.asset_type) != expected_asset_type:
        add_e.call("asset_type", "sai loại tài sản")
    if not doc.has("sample_id") or typeof(doc.sample_id) != TYPE_STRING or String(doc.sample_id) != sample_id:
        add_e.call("sample_id", "sai mẫu (tệp='%s', đang mở='%s')" % [str(doc.get("sample_id", "")), sample_id])
    if not doc.has("source_id") or typeof(doc.source_id) != TYPE_STRING or String(doc.source_id) != String(sess.source_id):
        add_e.call("source_id", "sai ID nguồn")
    if not doc.has("metadata_sha256") or typeof(doc.metadata_sha256) != TYPE_STRING or String(doc.metadata_sha256).to_lower() != String(sess.metadata_sha256).to_lower():
        add_e.call("metadata_sha256", "sai mã băm metadata.json nguồn")
    if not doc.has("dims") or typeof(doc.dims) != TYPE_ARRAY or (doc.dims as Array).size() != 2 or int((doc.dims as Array)[0]) != dims.x or int((doc.dims as Array)[1]) != dims.y:
        add_e.call("dims", "kích thước ảnh không khớp mẫu chuẩn (%dx%d)" % [dims.x, dims.y])
    if not doc.has("edited_layers") or typeof(doc.edited_layers) != TYPE_ARRAY:
        add_e.call("edited_layers", "thiếu mảng edited_layers")

    if not err_msgs.is_empty():
        return {"ok": false, "error_path": json_path, "error_fields": err_fields, "error_msg": "; ".join(err_msgs)}

    var base_dir := json_path.get_base_dir()
    var parsed_layers := {}
    var seen_lids := {}
    for entry_v: Variant in (doc.edited_layers as Array):
        if typeof(entry_v) != TYPE_DICTIONARY:
            add_e.call("edited_layers", "phần tử phải là đối tượng JSON")
            continue
        var entry: Dictionary = entry_v
        var lid := String(entry.get("layer_id", ""))
        if not (sess.layers as Dictionary).has(lid):
            add_e.call("edited_layers." + lid, "lớp '%s' không tồn tại trong mẫu '%s'" % [lid, sample_id])
            continue
        if seen_lids.has(lid):
            add_e.call("edited_layers." + lid, "trùng lớp '%s'" % lid)
            continue
        seen_lids[lid] = true

        var pb := PackedByteArray()
        var p_rel := String(entry.get("paint_rel_path", ""))
        if not p_rel.is_empty():
            if not _is_safe_rel_path(p_rel):
                add_e.call("edited_layers." + lid + ".paint_rel_path", "đường dẫn tương đối không an toàn")
                continue
            var pr := _load_png_strict(base_dir.path_join(p_rel), dims, String(entry.get("paint_sha256", "")))
            if not bool(pr.ok):
                add_e.call("edited_layers." + lid + ".paint", String(pr.error_msg))
                continue
            pb = (pr.image as Image).get_data()

        var mb := PackedByteArray()
        var m_rel := String(entry.get("mask_rel_path", ""))
        if not m_rel.is_empty():
            if not _is_safe_rel_path(m_rel):
                add_e.call("edited_layers." + lid + ".mask_rel_path", "đường dẫn tương đối không an toàn")
                continue
            var mr := _load_png_strict(base_dir.path_join(m_rel), dims, String(entry.get("mask_sha256", "")))
            if not bool(mr.ok):
                add_e.call("edited_layers." + lid + ".mask", String(mr.error_msg))
                continue
            var m_rgba := (mr.image as Image).get_data()
            var total_px: int = dims.x * dims.y
            mb.resize(total_px)
            for i in range(total_px):
                mb[i] = m_rgba[i * 4]

        parsed_layers[lid] = {"paint_bytes": pb, "mask_bytes": mb}

    if not err_msgs.is_empty():
        return {"ok": false, "error_path": json_path, "error_fields": err_fields, "error_msg": "; ".join(err_msgs)}

    return {
        "ok": true,
        "path": json_path,
        "version_id": ver_id,
        "parsed_layers": parsed_layers,
    }

func load_paint_file(json_path: String, sample_id: String, expected_asset_type: String = "character") -> Dictionary:
    var v := validate_paint_file(json_path, sample_id, expected_asset_type)
    if not bool(v.ok):
        return v
    var sess: Dictionary = sessions[sample_id]
    sess.active_stroke = {}
    _restore_saved_state(sess, v.parsed_layers as Dictionary)
    (sess.undo_stack as Array).clear()
    (sess.redo_stack as Array).clear()
    sess.loaded_path = json_path
    sess.loaded_version_id = String(v.version_id)
    sess.saved_fingerprint = _compute_fingerprint(sess)
    sess.saved_snapshot = _snapshot_saved_state(sess)
    return {
        "ok": true,
        "path": json_path,
        "version_id": String(v.version_id),
        "edited_count": (v.parsed_layers as Dictionary).size(),
    }
